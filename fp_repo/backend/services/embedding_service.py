"""Embedding Service - Generate embeddings using HuggingFace sentence-transformers.

This replaces the previous Ollama-based embedding API and loads a local
sentence-transformers model specified by `settings.EMBEDDING_MODEL`.
"""
from __future__ import annotations
from functools import lru_cache
from typing import List

import numpy as np
from sentence_transformers import SentenceTransformer

from backend.config import settings


class EmbeddingService:
    """Service for generating embeddings via sentence-transformers."""

    def __init__(self) -> None:
        self.model_name = settings.EMBEDDING_MODEL
        # Load model once; it will run on GPU if available, otherwise CPU.
        self._model = SentenceTransformer(self.model_name)
        self._dimension: int | None = None

    async def embed(self, text: str) -> list[float]:
        """Generate an embedding for a single text string."""
        # sentence-transformers is synchronous; calling it directly is fine for
        # 298A-scale workloads. If needed, this can be moved to a thread pool.
        emb = self._model.encode(text, convert_to_numpy=True)
        return emb.astype(float).tolist()

    async def embed_batch(self, texts: list[str], batch_size: int = 32) -> list[list[float]]:
        """Generate embeddings for multiple texts."""
        if not texts:
            return []

        # sentence-transformers supports batching internally.
        embs = self._model.encode(
            texts,
            batch_size=batch_size,
            convert_to_numpy=True,
            show_progress_bar=False,
        )
        return embs.astype(float).tolist()

    async def get_dimension(self) -> int:
        """Return the embedding dimensionality."""
        if self._dimension is None:
            test_embedding = await self.embed("dimension probe")
            self._dimension = len(test_embedding)
        return self._dimension

    def cosine_similarity(self, vec1: list[float], vec2: list[float]) -> float:
        """Calculate cosine similarity between two vectors."""
        a = np.array(vec1, dtype=float)
        b = np.array(vec2, dtype=float)
        if a.size == 0 or b.size == 0:
            return 0.0
        return float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b)))

    async def health_check(self) -> dict:
        """Check that the embedding model can be loaded and used."""
        try:
            test_emb = await self.embed("health check")
            return {
                "status": "healthy",
                "model": self.model_name,
                "dimension": len(test_emb),
            }
        except Exception as e:  # pragma: no cover - best effort health check
            return {
                "status": "unhealthy",
                "model": self.model_name,
                "error": str(e),
            }


@lru_cache()
def get_embedding_service() -> EmbeddingService:
    """Get cached embedding service instance."""
    return EmbeddingService()
