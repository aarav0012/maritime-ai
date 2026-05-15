# vectorstore/chroma_store.py

import chromadb
from chromadb.config import Settings
from pathlib import Path
from ingestion.chunker import Chunk
from embedding.embedder import Embedder


class ChromaStore:
    """
    Wraps ChromaDB for storing and querying regulation chunk embeddings.
    Persists to disk — survives restarts, no re-ingestion needed.
    """

    def __init__(
        self,
        persist_dir: str | Path = "vectorstore/chroma_data",
        collection_name: str = "maritime_regulations",
        embedder: Embedder | None = None,
    ):
        """
        Args:
            persist_dir: Folder where ChromaDB stores its data on disk.
            collection_name: Name of the ChromaDB collection.
            embedder: Embedder instance. If None, creates one automatically.
        """
        self.persist_dir = Path(persist_dir)
        self.persist_dir.mkdir(parents=True, exist_ok=True)
        self.collection_name = collection_name
        self.embedder = embedder or Embedder()

        # Persistent client — data survives between runs
        self.client = chromadb.PersistentClient(
            path=str(self.persist_dir),
        )

        # Get or create the collection
        # We manage embeddings ourselves so embedding_function=None
        self.collection = self.client.get_or_create_collection(
            name=collection_name,
            metadata={"hnsw:space": "cosine"},  # cosine similarity
        )

        print(f"[ChromaStore] Collection '{collection_name}' ready.")
        print(f"[ChromaStore] Documents in store: {self.collection.count()}")

    def add_chunks(self, chunks: list[Chunk], batch_size: int = 64) -> None:
        """
        Embed and store a list of Chunk objects into ChromaDB.
        Skips chunks that are already in the store (by chunk_id).

        Args:
            chunks: List of Chunk objects from the chunker.
            batch_size: How many chunks to embed and insert at once.
        """
        if not chunks:
            print("[ChromaStore] No chunks to add.")
            return

        # Filter out chunks already in the store
        existing_ids = set(self.collection.get(include=[])["ids"])
        new_chunks = [c for c in chunks if c.chunk_id not in existing_ids]

        if not new_chunks:
            print(f"[ChromaStore] All {len(chunks)} chunks already in store. Skipping.")
            return

        print(f"[ChromaStore] Adding {len(new_chunks)} new chunks (skipping {len(chunks) - len(new_chunks)} duplicates)...")

        # Process in batches
        for i in range(0, len(new_chunks), batch_size):
            batch = new_chunks[i : i + batch_size]

            ids = [c.chunk_id for c in batch]
            texts = [c.embed_text for c in batch]   # title + content (no HTML)
            embeddings = self.embedder.embed_batch(texts, show_progress=True)

            metadatas = [
                {
                    "article_id":    c.article_id,
                    "article_title": c.article_title,
                    "title":         c.title,
                    "source_doc":    c.source_doc,
                    "page_start":    c.page_start,
                    "has_table":     str(c.has_table),
                    "has_equation":  str(c.has_equation),
                    # Store full_content in metadata so we can retrieve it
                    "full_content":  c.full_content,
                }
                for c in batch
            ]

            self.collection.add(
                ids=ids,
                embeddings=embeddings,
                metadatas=metadatas,
                documents=texts,   # embed_text stored as the document
            )

            print(f"  → Batch {i // batch_size + 1}: {len(batch)} chunks added.")

        print(f"[ChromaStore] Done. Total in store: {self.collection.count()}")

    def query(
        self,
        query_text: str,
        k: int = 5,
    ) -> list[dict]:
        """
        Embed a query and return the top-k most similar chunks.

        Args:
            query_text: The user's question.
            k: Number of results to return.

        Returns:
            List of dicts, each with keys:
                - chunk_id
                - title
                - source_doc
                - page_start
                - full_content
                - has_table
                - has_equation
                - distance  (lower = more similar for cosine)
        """
        query_vector = self.embedder.embed(query_text)

        results = self.collection.query(
            query_embeddings=[query_vector],
            n_results=k,
            include=["metadatas", "distances"],
        )

        output = []
        for meta, dist in zip(results["metadatas"][0], results["distances"][0]):
            output.append({
                "chunk_id":     results["ids"][0][len(output)],
                "title":        meta["title"],
                "source_doc":   meta["source_doc"],
                "page_start":   meta["page_start"],
                "full_content": meta["full_content"],
                "has_table":    meta["has_table"] == "True",
                "has_equation": meta["has_equation"] == "True",
                "distance":     dist,
            })

        return output

    def count(self) -> int:
        """Return total number of chunks in the store."""
        return self.collection.count()

    def reset(self) -> None:
        """
        Delete and recreate the collection.
        Use this if you want to re-ingest from scratch.
        """
        self.client.delete_collection(self.collection_name)
        self.collection = self.client.get_or_create_collection(
            name=self.collection_name,
            metadata={"hnsw:space": "cosine"},
        )
        print(f"[ChromaStore] Collection reset. Store is now empty.")