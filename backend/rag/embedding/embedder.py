# embedding/embedder.py

from sentence_transformers import SentenceTransformer
import torch
from pathlib import Path


class Embedder:
    """
    Wraps a sentence-transformer bi-encoder for embedding text.
    Used for both ingestion (embedding chunks) and retrieval (embedding queries).
    """

    def __init__(
        self,
        model_name: str = "sentence-transformers/msmarco-distilbert-base-v3",
        device: str | None = None,
    ):
        """
        Args:
            model_name: HuggingFace model identifier.
            device: 'cuda', 'cpu', or None (auto-detect).
        """
        if device is None:
            device = "cuda" if torch.cuda.is_available() else "cpu"

        self.device = device
        self.model_name = model_name

        print(f"[Embedder] Loading model: {model_name}")
        print(f"[Embedder] Device: {device}")

        self.model = SentenceTransformer(model_name, device=device)
        print(f"[Embedder] Model loaded. Embedding dim: {self.get_dimension()}")

    def get_dimension(self) -> int:
        """Return the embedding vector size for this model."""
        return self.model.get_embedding_dimension()

    def embed(self, text: str) -> list[float]:
        """
        Embed a single string.
        Used for query embedding at retrieval time.

        Args:
            text: Query or short text to embed.

        Returns:
            List of floats (the embedding vector).
        """
        vector = self.model.encode(
            text,
            convert_to_numpy=True,
            normalize_embeddings=True,   # cosine similarity works best with L2-normalized vectors
            show_progress_bar=False,
        )
        return vector.tolist()

    def embed_batch(
        self,
        texts: list[str],
        batch_size: int = 64,
        show_progress: bool = True,
    ) -> list[list[float]]:
        """
        Embed a list of strings in batches.
        Used during ingestion to embed all chunks efficiently.

        Args:
            texts: List of strings to embed.
            batch_size: How many to process at once (tune based on VRAM).
            show_progress: Show tqdm progress bar.

        Returns:
            List of embedding vectors (same order as input).
        """
        vectors = self.model.encode(
            texts,
            batch_size=batch_size,
            convert_to_numpy=True,
            normalize_embeddings=True,
            show_progress_bar=show_progress,
        )
        return vectors.tolist()