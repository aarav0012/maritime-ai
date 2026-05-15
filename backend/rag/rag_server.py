"""
rag_server.py — FastAPI server for Maritime RAG Pipeline
=========================================================
Exposes two endpoints consumed by the maritime-ai voice assistant frontend:

    GET  /health   → liveness check
    POST /search   → retrieve regulation chunks for a query

The frontend calls /search when Gemini triggers the search_knowledge_base
tool. This server returns raw chunks — Gemini does the generation and TTS.
No LLM call is made here (Groq is NOT used in this path).

Run from the rag/ directory:
    uvicorn rag_server:app --host 0.0.0.0 --port 8000 --reload

Environment:
    No extra env vars needed beyond what pipeline.py already uses.
    GROQ_API_KEY is NOT required (retriever-only path).
"""

import re
import logging
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

# ─────────────────────────────────────────────────────────────────────────────
# Logging
# ─────────────────────────────────────────────────────────────────────────────

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger("rag_server")


# ─────────────────────────────────────────────────────────────────────────────
# Constants
# ─────────────────────────────────────────────────────────────────────────────

DEFAULT_K             = 5      # chunks to retrieve per query
MAX_CHARS_PER_CHUNK   = 1500   # truncation limit — keeps token budget under 12k TPM
WARMUP_QUERY          = "general survey requirements for classed vessels"


# ─────────────────────────────────────────────────────────────────────────────
# Chunk content preparation
# ─────────────────────────────────────────────────────────────────────────────

def _prepare_content(raw_content: str, max_chars: int = MAX_CHARS_PER_CHUNK) -> str:
    """
    Strip HTML table markup and truncate content before sending to the frontend.

    Why strip HTML here:
      - embed_text (no HTML) was used for retrieval — already done
      - full_content (with HTML) is useful for the LLM, but Gemini receives
        the content as plain text inside a tool response, so HTML tags add
        noise without adding value
      - Stripping also reduces token count significantly for table-heavy chunks

    The row data is preserved — only the <tag> wrappers are removed.
    """
    # Remove HTML tags but keep the text content between them
    content = re.sub(r'<[^>]+>', ' ', raw_content)
    # Collapse multiple whitespace
    content = re.sub(r'\s+', ' ', content).strip()
    # Truncate with marker so Gemini knows the chunk was cut
    if len(content) > max_chars:
        content = content[:max_chars] + "... [truncated]"
    return content


# ─────────────────────────────────────────────────────────────────────────────
# App state — retriever lives here across requests
# ─────────────────────────────────────────────────────────────────────────────

class AppState:
    retriever = None
    ready: bool = False
    startup_error: str | None = None


state = AppState()


# ─────────────────────────────────────────────────────────────────────────────
# Lifespan — warm up on startup
# ─────────────────────────────────────────────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Initialise and warm up the retriever at startup.

    Loading the sentence-transformer model + ChromaDB on first request
    causes a 7-10s spike that would breach the frontend's 5s timeout.
    Warming up here moves that cost to server start, not first query.
    """
    log.info("Starting up — loading retriever...")
    t0 = time.time()

    try:
        from dotenv import load_dotenv
        load_dotenv()

        from retrieval.retriever import Retriever
        state.retriever = Retriever(default_k=DEFAULT_K)

        # Warm-up query: forces model weights onto CUDA and opens ChromaDB
        log.info(f"Running warm-up query: '{WARMUP_QUERY}'")
        state.retriever.retrieve_with_fallback(WARMUP_QUERY, k=1)

        state.ready = True
        log.info(f"Retriever ready in {time.time() - t0:.2f}s")

    except Exception as e:
        state.startup_error = str(e)
        log.error(f"Startup failed: {e}")
        # Don't raise — let the app start so /health can report the error

    yield  # server runs here

    log.info("Shutting down.")


# ─────────────────────────────────────────────────────────────────────────────
# App
# ─────────────────────────────────────────────────────────────────────────────

app = FastAPI(
    title="Maritime RAG API",
    description="Retrieval endpoint for maritime KR regulation Q&A",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",   # Vite dev server
        "http://localhost:4173",   # Vite preview
        "http://localhost:3000",   # fallback
    ],
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


# ─────────────────────────────────────────────────────────────────────────────
# Schemas — must match exactly what the frontend expects
# ─────────────────────────────────────────────────────────────────────────────

class SearchRequest(BaseModel):
    query: str
    category: str | None = None   # optional — reserved for future filtering


class Chunk(BaseModel):
    content: str          # plain text, HTML stripped, truncated
    source: str           # PDF filename (e.g. "PART 8_2025.pdf")
    score: float | None   # similarity score: 1.0 = identical, 0.0 = unrelated


class SearchResponse(BaseModel):
    query: str
    chunks: list[Chunk]
    used_fallback: bool   # True = weak retrieval signal — Gemini should caveat its answer


# ─────────────────────────────────────────────────────────────────────────────
# Endpoints
# ─────────────────────────────────────────────────────────────────────────────

@app.get("/health")
def health():
    """
    Liveness + readiness check.
    The frontend polls this before connecting a voice session.
    Returns 200 if ready, 503 if startup failed.
    """
    if state.startup_error:
        raise HTTPException(
            status_code=503,
            detail=f"RAG server failed to start: {state.startup_error}",
        )
    if not state.ready:
        raise HTTPException(status_code=503, detail="RAG server is still starting up.")
    return {"status": "ok"}


@app.post("/search", response_model=SearchResponse)
def search(request: SearchRequest, req: Request):
    """
    Main retrieval endpoint.

    Called by the frontend when Gemini triggers the search_knowledge_base
    tool call. Returns top-k regulation chunks for the query.

    Flow:
        1. Embed the query (sentence-transformer on CUDA)
        2. Cosine search over 10,969 chunks in ChromaDB
        3. Strip HTML, truncate, convert distance → score
        4. Return chunks — Gemini generates the spoken answer from these
    """
    if not state.ready:
        raise HTTPException(status_code=503, detail="RAG server not ready yet.")

    query = request.query.strip()
    if not query:
        raise HTTPException(status_code=400, detail="Query must not be empty.")

    log.info(f"Search | query='{query[:80]}' | category={request.category}")
    t0 = time.time()

    try:
        results, used_fallback = state.retriever.retrieve_with_fallback(
            query=query,
            k=DEFAULT_K,
        )
    except Exception as e:
        log.error(f"Retrieval error: {e}")
        raise HTTPException(status_code=500, detail=f"Retrieval failed: {str(e)}")

    elapsed = time.time() - t0
    top_dist = f"{results[0]['distance']:.4f}" if results else "n/a"
    log.info(
        f"Retrieved {len(results)} chunks in {elapsed:.2f}s | "
        f"used_fallback={used_fallback} | "
        f"top_distance={top_dist}"
    )

    chunks = [
        Chunk(
            content=_prepare_content(r["full_content"]),
            source=r["source_doc"],
            # Convert cosine distance (0=identical) → similarity score (1=identical)
            score=round(1.0 - r["distance"], 4),
        )
        for r in results
    ]

    return SearchResponse(
        query=query,
        chunks=chunks,
        used_fallback=used_fallback,
    )


# ─────────────────────────────────────────────────────────────────────────────
# Dev entry point
# ─────────────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("rag_server:app", host="0.0.0.0", port=8000, reload=True)