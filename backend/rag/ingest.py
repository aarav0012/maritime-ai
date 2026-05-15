# ingest.py
# Run this once to populate the vector store with all your PDFs.
# Run it again whenever you add new PDFs — it skips already-ingested chunks.

import argparse
from pathlib import Path
from ingestion.chunker import build_chunks_from_directory
from embedding.embedder import Embedder
from vectorstore.chroma_store import ChromaStore


def run_ingestion(
    pdf_dir: str = "data",
    persist_dir: str = "vectorstore/chroma_data",
    collection_name: str = "maritime_regulations",
    reset: bool = False,
):
    print("=" * 60)
    print("Maritime RAG — Ingestion Pipeline")
    print("=" * 60)

    pdf_dir = Path(pdf_dir)
    if not pdf_dir.exists():
        raise FileNotFoundError(f"PDF directory not found: {pdf_dir}")

    pdf_count = len(list(pdf_dir.glob("*.pdf")))
    print(f"\nPDF directory : {pdf_dir.resolve()}")
    print(f"PDFs found    : {pdf_count}")
    print(f"Vector store  : {persist_dir}")
    print(f"Collection    : {collection_name}")
    print(f"Reset store   : {reset}\n")

    if pdf_count == 0:
        print("[ERROR] No PDFs found. Add your regulation PDFs to the data/ folder.")
        return

    # Step 1: Build chunks from all PDFs
    print("─" * 60)
    print("Step 1/3 — Parsing and chunking PDFs")
    print("─" * 60)
    chunks = build_chunks_from_directory(pdf_dir)

    if not chunks:
        print("[ERROR] No chunks produced. Check your PDF files.")
        return

    # Step 2: Load embedder and vector store
    print("\n" + "─" * 60)
    print("Step 2/3 — Loading embedder and vector store")
    print("─" * 60)
    embedder = Embedder()
    store = ChromaStore(
        persist_dir=persist_dir,
        collection_name=collection_name,
        embedder=embedder,
    )

    if reset:
        print("[ingest] Resetting vector store...")
        store.reset()

    # Step 3: Embed and store chunks
    print("\n" + "─" * 60)
    print("Step 3/3 — Embedding and storing chunks")
    print("─" * 60)
    store.add_chunks(chunks)

    # Summary
    print("\n" + "=" * 60)
    print("Ingestion complete.")
    print(f"  Total chunks in store : {store.count()}")
    print(f"  PDFs processed        : {pdf_count}")
    print("=" * 60)
    print("\nYou can now run the pipeline. The store persists on disk —")
    print("no need to re-ingest unless you add new PDFs.\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Ingest maritime regulation PDFs into the RAG vector store."
    )
    parser.add_argument(
        "--pdf-dir",
        type=str,
        default="data",
        help="Folder containing regulation PDFs (default: data/)",
    )
    parser.add_argument(
        "--persist-dir",
        type=str,
        default="vectorstore/chroma_data",
        help="Where ChromaDB stores its data (default: vectorstore/chroma_data)",
    )
    parser.add_argument(
        "--collection",
        type=str,
        default="maritime_regulations",
        help="ChromaDB collection name (default: maritime_regulations)",
    )
    parser.add_argument(
        "--reset",
        action="store_true",
        help="Wipe the store before ingesting. Use when re-ingesting from scratch.",
    )
    args = parser.parse_args()

    run_ingestion(
        pdf_dir=args.pdf_dir,
        persist_dir=args.persist_dir,
        collection_name=args.collection,
        reset=args.reset,
    )