# pipeline.py

from dotenv import load_dotenv
load_dotenv()

from dataclasses import dataclass
from embedding.embedder import Embedder
from vectorstore.chroma_store import ChromaStore
from retrieval.retriever import Retriever
from generation.prompt_builder import (
    build_messages,
    format_answer_with_sources,
    SYSTEM_INSTRUCTIONS,
)
from groq import Groq
import os


@dataclass
class RAGResponse:
    """Structured response from the RAG pipeline."""
    query: str                  # original question
    answer: str                 # LLM-generated answer
    answer_with_sources: str    # answer + formatted source citations
    sources: list[dict]         # raw retrieval results
    used_fallback: bool         # True if retrieval fell back (weak results)
    retrieved_count: int        # how many chunks were retrieved

def _truncate_chunks(results: list[dict], max_chars_per_chunk: int = 1500) -> list[dict]:
    """
    Truncate full_content per chunk to stay within LLM token limits.
    HTML tables are stripped first (high token cost, low info density at scale),
    then text is truncated. A marker is appended so the LLM knows it was cut.
    """
    import re
    truncated = []
    for r in results:
        chunk = dict(r)  # don't mutate the original
        content = chunk.get("full_content", "")
        # Strip HTML table markup — keeps text rows but removes <table><tr><td> noise
        content = re.sub(r'<[^>]+>', ' ', content)
        content = re.sub(r'\s+', ' ', content).strip()
        if len(content) > max_chars_per_chunk:
            content = content[:max_chars_per_chunk] + "... [truncated]"
        chunk["full_content"] = content
        truncated.append(chunk)
    return truncated

class RAGPipeline:
    """
    End-to-end RAG pipeline.
    Call query() with a question string → get a RAGResponse back.
    This is the only class your voice assistant needs to import.
    """

    def __init__(
        self,
        groq_api_key: str | None = None,
        groq_model: str = "llama-3.3-70b-versatile",
        persist_dir: str = "vectorstore/chroma_data",
        collection_name: str = "maritime_regulations",
        default_k: int = 5,
    ):
        """
        Args:
            groq_api_key: Your Groq API key. If None, reads from
                          GROQ_API_KEY environment variable.
            groq_model: Which Groq model to use for generation.
            persist_dir: Path to ChromaDB data folder.
            collection_name: ChromaDB collection name.
            default_k: Default number of chunks to retrieve.
        """
        # ── Load shared embedder ──────────────────────────────────────────
        self.embedder = Embedder()

        # ── Load vector store (reads from disk — no re-ingestion) ─────────
        self.store = ChromaStore(
            persist_dir=persist_dir,
            collection_name=collection_name,
            embedder=self.embedder,
        )

        if self.store.count() == 0:
            raise RuntimeError(
                "Vector store is empty. Run ingest.py first to populate it."
            )

        # ── Set up retriever ──────────────────────────────────────────────
        self.retriever = Retriever(
            store=self.store,
            embedder=self.embedder,
            default_k=default_k,
        )

        # ── Set up Groq ───────────────────────────────────────────────────
        api_key = groq_api_key or os.getenv("GROQ_API_KEY")
        if not api_key:
            raise ValueError(
                "Groq API key not found. Pass it directly or set "
                "the GROQ_API_KEY environment variable."
            )
        self.llm = Groq(api_key=api_key)
        self.groq_model = groq_model

        print(f"[RAGPipeline] Ready. Store has {self.store.count()} chunks.")
        print(f"[RAGPipeline] LLM: {groq_model}")

    def query(
        self,
        question: str,
        k: int | None = None,
    ) -> RAGResponse:
        """
        Run the full RAG pipeline on a question.

        Args:
            question: The user's question in natural language.
            k: Number of chunks to retrieve. Uses default_k if None.

        Returns:
            RAGResponse with answer, sources, and metadata.
        """
        # Step 1: Retrieve relevant chunks
        results, used_fallback = self.retriever.retrieve_with_fallback(
            query=question,
            k=k,
        )

        results = _truncate_chunks(results, max_chars_per_chunk=1500)


        # Step 2: Format retrieved chunks into prompt context
        formatted_rules = self.retriever.format_for_prompt(results)

        # Step 3: Build messages for Groq (OpenAI-compatible format)
        messages = build_messages(
            query=question,
            formatted_rules=formatted_rules,
        )

        # Step 4: Call Groq
        response = self.llm.chat.completions.create(
            model=self.groq_model,
            messages=messages,          # [{"role": "system", ...}, {"role": "user", ...}]
            temperature=0.1,            # low temp = factual, grounded
            max_tokens=1024,
        )

        answer = response.choices[0].message.content.strip()

        # Step 5: Format answer with source citations
        answer_with_sources = format_answer_with_sources(answer, results)

        return RAGResponse(
            query=question,
            answer=answer,
            answer_with_sources=answer_with_sources,
            sources=results,
            used_fallback=used_fallback,
            retrieved_count=len(results),
        )

    def query_text(self, question: str, k: int | None = None) -> str:
        """
        Simplified version of query() — returns just the answer string
        with sources appended. Use this for quick testing or voice output.
        """
        return self.query(question, k=k).answer_with_sources