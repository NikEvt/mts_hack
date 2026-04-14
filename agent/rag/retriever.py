"""
Hybrid retriever: dense (semantic) + sparse (BM25) search against Qdrant.

Day 1 (use_sparse=False): dense-only search with a single Qdrant query.
Week 1 (use_sparse=True):  both searches run concurrently; results merged
                            with Reciprocal Rank Fusion (RRF, k=60).

Graceful degradation: if Qdrant is unreachable, retrieve() returns [] so
the AgentLoop falls back to the static few-shot prompt only.
"""

from __future__ import annotations

import asyncio
import logging
import pickle
from dataclasses import dataclass
from pathlib import Path

logger = logging.getLogger(__name__)

_BM25_VOCAB_PATH = Path(__file__).parent / "bm25_vocab.pkl"
_RRF_K = 60


@dataclass
class RetrievedChunk:
    text: str
    source: str
    symbol: str
    kind: str
    framework: str
    lua_version: str
    score: float


class PassthroughReranker:
    """Week 2 stub — returns input unchanged."""

    async def rerank(self, query: str, chunks: list[RetrievedChunk]) -> list[RetrievedChunk]:
        return chunks


class HybridRetriever:
    """Retrieves top-K Lua snippets from Qdrant using dense + optional BM25 search."""

    COLLECTION = "lua_rag"

    def __init__(
        self,
        qdrant_url: str = "http://localhost:6333",
        collection_name: str = "lua_rag",
        embedder=None,
        top_k: int = 5,
        score_threshold: float = 0.45,
        use_sparse: bool = False,
    ) -> None:
        try:
            from qdrant_client import AsyncQdrantClient  # type: ignore
        except ImportError as exc:
            raise ImportError(
                "qdrant-client is required for RAG. "
                "Install it with: pip install qdrant-client"
            ) from exc

        self._client = AsyncQdrantClient(url=qdrant_url)
        self._collection = collection_name
        self._embedder = embedder
        self._top_k = top_k
        self._score_threshold = score_threshold
        self._use_sparse = use_sparse
        self._reranker = PassthroughReranker()

        # Load BM25 encoder if sparse mode requested
        self._bm25_encoder = None
        if use_sparse:
            self._bm25_encoder = _load_bm25_encoder()

    async def retrieve(
        self,
        query: "NormalisedQuery",  # noqa: F821
        filters=None,
    ) -> list[RetrievedChunk]:
        """Return up to top_k chunks relevant to the query.

        Returns [] on any Qdrant error (graceful degradation).
        """
        try:
            return await self._retrieve(query, filters)
        except Exception as exc:
            logger.warning("RAG retrieval failed (%s). Returning empty.", exc)
            return []

    async def _retrieve(self, query, filters) -> list[RetrievedChunk]:
        from qdrant_client.models import Filter, FieldCondition, MatchAny  # type: ignore

        # Build Qdrant filter from framework hint
        qdrant_filter = filters or _build_filter(query.framework_hint)

        if self._use_sparse and self._bm25_encoder:
            dense_results, sparse_results = await asyncio.gather(
                self._dense_search(query.task_description, qdrant_filter),
                self._sparse_search(query.keywords, qdrant_filter),
            )
            candidates = _rrf_merge(dense_results, sparse_results, k=_RRF_K)
        else:
            candidates = await self._dense_search(query.task_description, qdrant_filter)

        # Score threshold filter
        candidates = [c for c in candidates if c.score >= self._score_threshold]

        # Dedup by (source, symbol)
        seen: set[tuple[str, str]] = set()
        deduped: list[RetrievedChunk] = []
        for c in candidates:
            key = (c.source, c.symbol)
            if key not in seen:
                seen.add(key)
                deduped.append(c)

        # Token budget guard: total chunk chars ≤ 2000
        selected: list[RetrievedChunk] = []
        total_chars = 0
        for c in deduped[: self._top_k]:
            if total_chars + len(c.text) > 2000:
                break
            selected.append(c)
            total_chars += len(c.text)

        selected = await self._reranker.rerank(query.task_description, selected)
        return selected

    async def _dense_search(self, text: str, qdrant_filter) -> list[RetrievedChunk]:
        vector = self._embedder.embed(text)
        results = await self._client.query_points(
            collection_name=self._collection,
            query=vector,
            using="dense",
            query_filter=qdrant_filter,
            limit=self._top_k * 2,
            with_payload=True,
        )
        return [_point_to_chunk(r, r.score) for r in results.points]

    async def _sparse_search(self, keywords: list[str], qdrant_filter) -> list[RetrievedChunk]:
        from qdrant_client.models import SparseVector  # type: ignore

        if not keywords or not self._bm25_encoder:
            return []

        encoded = list(self._bm25_encoder.encode([" ".join(keywords)]))[0]
        results = await self._client.query_points(
            collection_name=self._collection,
            query=SparseVector(indices=encoded.indices.tolist(), values=encoded.values.tolist()),
            using="bm25",
            query_filter=qdrant_filter,
            limit=self._top_k * 2,
            with_payload=True,
        )
        return [_point_to_chunk(r, r.score) for r in results.points]

    async def close(self) -> None:
        await self._client.close()


# ── Helpers ───────────────────────────────────────────────────────────────────

def _point_to_chunk(point, score: float) -> RetrievedChunk:
    p = point.payload or {}
    return RetrievedChunk(
        text=p.get("text", ""),
        source=p.get("source", ""),
        symbol=p.get("symbol", ""),
        kind=p.get("kind", ""),
        framework=p.get("framework", ""),
        lua_version=p.get("lua_version", ""),
        score=score,
    )


def _rrf_merge(
    dense: list[RetrievedChunk],
    sparse: list[RetrievedChunk],
    k: int = 60,
) -> list[RetrievedChunk]:
    """Reciprocal Rank Fusion of two ranked lists."""
    scores: dict[tuple[str, str], float] = {}
    chunks: dict[tuple[str, str], RetrievedChunk] = {}

    for rank, chunk in enumerate(dense):
        key = (chunk.source, chunk.symbol)
        scores[key] = scores.get(key, 0.0) + 1.0 / (k + rank + 1)
        chunks[key] = chunk

    for rank, chunk in enumerate(sparse):
        key = (chunk.source, chunk.symbol)
        scores[key] = scores.get(key, 0.0) + 1.0 / (k + rank + 1)
        if key not in chunks:
            chunks[key] = chunk

    merged = sorted(chunks.keys(), key=lambda ky: scores[ky], reverse=True)
    result = []
    for key in merged:
        c = chunks[key]
        result.append(RetrievedChunk(
            text=c.text,
            source=c.source,
            symbol=c.symbol,
            kind=c.kind,
            framework=c.framework,
            lua_version=c.lua_version,
            score=scores[key],
        ))
    return result


def _build_filter(framework_hint: str):
    """Build a Qdrant filter from the framework hint."""
    try:
        from qdrant_client.models import Filter, FieldCondition, MatchAny  # type: ignore
    except ImportError:
        return None

    if not framework_hint:
        return None

    framework_map = {
        "wf_vars":    ["wf_vars", "general"],
        "utils_array": ["utils_array", "general"],
        "datetime":   ["datetime", "general"],
        "string_ops": ["string_ops", "general"],
        "algorithms": ["general"],
    }
    values = framework_map.get(framework_hint, ["general"])
    return Filter(must=[FieldCondition(key="framework", match=MatchAny(any=values))])


def _load_bm25_encoder():
    if _BM25_VOCAB_PATH.exists():
        try:
            with open(_BM25_VOCAB_PATH, "rb") as f:
                encoder = pickle.load(f)
            logger.info("BM25 encoder loaded from %s", _BM25_VOCAB_PATH)
            return encoder
        except Exception as exc:
            logger.warning("Failed to load BM25 encoder: %s", exc)
    else:
        logger.info("BM25 vocab not found at %s — sparse search disabled.", _BM25_VOCAB_PATH)
    return None
