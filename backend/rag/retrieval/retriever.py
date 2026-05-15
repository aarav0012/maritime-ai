# retrieval/retriever.py

from vectorstore.chroma_store import ChromaStore
from embedding.embedder import Embedder


class Retriever:
    """
    Thin wrapper around ChromaStore that handles retrieval logic.
    This is the only component the pipeline talks to for fetching context.
    """

    def __init__(
        self,
        store: ChromaStore | None = None,
        embedder: Embedder | None = None,
        default_k: int = 5,
    ):
        """
        Args:
            store: ChromaStore instance. If None, creates one with defaults.
            embedder: Embedder instance. Shared with store if provided.
            default_k: Default number of chunks to retrieve per query.
        """
        self.embedder = embedder or Embedder()
        self.store = store or ChromaStore(embedder=self.embedder)
        self.default_k = default_k

    def retrieve(
        self,
        query: str,
        k: int | None = None,
        filter_has_table: bool = False,
        max_distance: float = 0.8,
    ) -> list[dict]:
        """
        Retrieve the top-k most relevant chunks for a query.

        Args:
            query: The user's question in natural language.
            k: Number of results. Defaults to self.default_k.
            filter_has_table: If True, only return chunks that contain tables.
            max_distance: Discard results with cosine distance above this threshold.
                          0.0 = identical, 1.0 = completely unrelated.
                          0.8 is a generous cutoff — tighten to 0.6 once tuned.

        Returns:
            List of result dicts (same schema as ChromaStore.query), filtered
            and ranked by relevance. Empty list if nothing relevant found.
        """
        k = k or self.default_k

        # Retrieve more than k so we have room to filter
        fetch_k = k * 2 if filter_has_table else k

        results = self.store.query(query_text=query, k=fetch_k)

        # Filter by distance threshold
        results = [r for r in results if r["distance"] <= max_distance]

        # Optionally filter to only chunks with tables
        if filter_has_table:
            results = [r for r in results if r["has_table"]]

        # Return top-k after filtering
        return results[:k]

    def retrieve_with_fallback(
        self,
        query: str,
        k: int | None = None,
    ) -> tuple[list[dict], bool]:
        """
        Retrieve chunks. If nothing passes the distance threshold,
        fall back to returning the top-k regardless of distance.

        Args:
            query: The user's question.
            k: Number of results.

        Returns:
            Tuple of (results, used_fallback).
            used_fallback=True means results may be weakly relevant.
        """
        k = k or self.default_k
        results = self.retrieve(query, k=k)

        if results:
            return results, False

        # Fallback — return top-k with no distance filter
        fallback = self.store.query(query_text=query, k=k)
        return fallback, True

    def format_for_prompt(self, results: list[dict]) -> str:
        """
        Format retrieved chunks into the block that goes into the LLM prompt.

        Args:
            results: List of result dicts from retrieve().

        Returns:
            Formatted string ready to be inserted into the prompt.
        """
        if not results:
            return "No relevant regulation articles found."

        blocks = []
        for i, r in enumerate(results, start=1):
            block = (
                f"Rule {i}\n"
                f"Title: {r['title']}\n"
                f"Source: {r['source_doc']} (Page {r['page_start']})\n"
                f"Content:\n{r['full_content']}"
            )
            blocks.append(block)

        return "\n\n" + ("-" * 60 + "\n\n").join(blocks)