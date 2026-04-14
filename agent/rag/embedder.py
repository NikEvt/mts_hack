"""
Dense embedding wrapper around fastembed (ONNX Runtime, no PyTorch required).

Uses BAAI/bge-small-en-v1.5 by default: 384-dim, ~50 MB, CPU-only.
fastembed applies the BGE query prefix automatically via query_embed().

embed() results are cached in RAM (LRU, max 256 entries ≈ ~1 MB).
VRAM is reserved entirely for Ollama — the cache must never touch the GPU.
"""

from __future__ import annotations

import logging

from cachetools import LRUCache

logger = logging.getLogger(__name__)

# ~256 query strings * 384 floats * 4 bytes ≈ 400 KB RAM
_EMBED_CACHE_SIZE = 256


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
        self._cache: LRUCache = LRUCache(maxsize=_EMBED_CACHE_SIZE)
        logger.info("Embedding model ready.")

    def embed(self, text: str) -> list[float]:
        """Embed a single query string (uses BGE query prefix automatically).

        Result is cached in RAM by exact text match. Repeated or similar
        queries skip the ONNX inference entirely.
        """
        cached = self._cache.get(text)
        if cached is not None:
            logger.debug("Embedder cache hit (size=%d)", len(self._cache))
            return cached
        result = list(self._model.query_embed([text]))
        vector = result[0].tolist()
        self._cache[text] = vector
        return vector

    def embed_passage(self, text: str) -> list[float]:
        """Embed a corpus passage (no query prefix)."""
        result = list(self._model.embed([text]))
        return result[0].tolist()

    def embed_batch(self, texts: list[str], batch_size: int = 64) -> list[list[float]]:
        """Embed a list of corpus passages in batches."""
        results = list(self._model.embed(texts, batch_size=batch_size))
        return [v.tolist() for v in results]
