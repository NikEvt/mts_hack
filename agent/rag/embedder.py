"""
Dense embedding wrapper around fastembed (ONNX Runtime, no PyTorch required).

Uses BAAI/bge-small-en-v1.5 by default: 384-dim, ~50 MB, CPU-only.
fastembed applies the BGE query prefix automatically via query_embed().
"""

from __future__ import annotations

import logging

logger = logging.getLogger(__name__)


class Embedder:
    """Produces 384-dim dense vectors using fastembed + ONNX Runtime."""

    def __init__(self, model_name: str = "BAAI/bge-small-en-v1.5", device: str = "cpu") -> None:
        try:
            from fastembed import TextEmbedding  # type: ignore
        except ImportError as exc:
            raise ImportError(
                "fastembed is required for RAG. "
                "Install it with: pip install fastembed"
            ) from exc

        logger.info("Loading embedding model %s …", model_name)
        # fastembed downloads the model on first use (~50 MB ONNX file)
        self._model = TextEmbedding(model_name=model_name)
        self._model_name = model_name
        logger.info("Embedding model ready.")

    def embed(self, text: str) -> list[float]:
        """Embed a single query string (uses BGE query prefix automatically)."""
        result = list(self._model.query_embed([text]))
        return result[0].tolist()

    def embed_passage(self, text: str) -> list[float]:
        """Embed a corpus passage (no query prefix)."""
        result = list(self._model.embed([text]))
        return result[0].tolist()

    def embed_batch(self, texts: list[str], batch_size: int = 64) -> list[list[float]]:
        """Embed a list of corpus passages in batches."""
        results = list(self._model.embed(texts, batch_size=batch_size))
        return [v.tolist() for v in results]
