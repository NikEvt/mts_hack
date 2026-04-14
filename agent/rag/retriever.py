"""
Hybrid retriever: dense (semantic) + sparse (BM25) search against Qdrant.

Dense-only (use_sparse=False): один Qdrant-запрос.
Hybrid (use_sparse=True): параллельные dense + BM25, объединяются через RRF (k=60).
Graceful degradation: при недоступности Qdrant retrieve() возвращает [].
"""

from __future__ import annotations

import asyncio
import logging
import pickle
from dataclasses import dataclass
from pathlib import Path

logger = logging.getLogger(__name__)

_BM25_VOCAB_PATH = Path(__file__).parent / "bm25_vocab.pkl"
_RRF_K = 60  # Reciprocal Rank Fusion constant (стандартное значение в IR-литературе)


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
    """Заглушка reranker'а — возвращает вход без изменений."""

    async def rerank(self, query: str, chunks: list[RetrievedChunk]) -> list[RetrievedChunk]:
        return chunks


class HybridRetriever:
    """Достаёт top-K Lua-сниппетов из Qdrant через dense + опциональный BM25."""

    COLLECTION = "lua_rag"

    def __init__(
        self,
        qdrant_url: str = "http://localhost:6333",
        collection_name: str = "lua_rag",
        embedder=None,
        top_k: int = 5,
        score_threshold: float = 0.45,
        use_sparse: bool = False,
        token_budget: int = 2000,
    ) -> None:
        try:
            from qdrant_client import AsyncQdrantClient  # type: ignore
        except ImportError as exc:
            raise ImportError("qdrant-client is required for RAG. Install: pip install qdrant-client") from exc

        self._client = AsyncQdrantClient(url=qdrant_url)
        self._collection = collection_name
        self._embedder = embedder
        self._top_k = top_k
        self._score_threshold = score_threshold
        self._use_sparse = use_sparse
        self._token_budget = token_budget
        self._reranker = PassthroughReranker()

        self._bm25_encoder = None
        if use_sparse:
            self._bm25_encoder = _load_bm25_encoder()

    async def retrieve(
        self,
        query: "NormalisedQuery",  # noqa: F821
        filters=None,
    ) -> list[RetrievedChunk]:
        """Возвращает до top_k чанков. При ошибке Qdrant — []."""
        try:
            return await self._retrieve(query, filters)
        except Exception as exc:
            logger.warning("RAG retrieval failed (%s). Returning empty.", exc)
            return []

    async def _retrieve(self, query, filters) -> list[RetrievedChunk]:
        qdrant_filter = filters or _build_filter(query.framework_hint)

        if self._use_sparse and self._bm25_encoder:
            dense_results, sparse_results = await asyncio.gather(
                self._dense_search(query.task_description, qdrant_filter),
                self._sparse_search(query.keywords, qdrant_filter),
            )
            candidates = _rrf_merge(dense_results, sparse_results, k=_RRF_K)
        else:
            candidates = await self._dense_search(query.task_description, qdrant_filter)

        candidates = [c for c in candidates if c.score >= self._score_threshold]

        seen: set[tuple[str, str]] = set()
        deduped: list[RetrievedChunk] = []
        for c in candidates:
            key = (c.source, c.symbol)
            if key not in seen:
                seen.add(key)
                deduped.append(c)

        selected: list[RetrievedChunk] = []
        total_chars = 0
        for c in deduped[: self._top_k]:
            if total_chars + len(c.text) > self._token_budget:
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
    k: int = _RRF_K,
) -> list[RetrievedChunk]:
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
    return [
        RetrievedChunk(
            text=chunks[key].text,
            source=chunks[key].source,
            symbol=chunks[key].symbol,
            kind=chunks[key].kind,
            framework=chunks[key].framework,
            lua_version=chunks[key].lua_version,
            score=scores[key],
        )
        for key in merged
    ]


def _build_filter(framework_hint: str):
    try:
        from qdrant_client.models import Filter, FieldCondition, MatchAny  # type: ignore
    except ImportError:
        return None

    if not framework_hint:
        return None

    framework_map = {
        "wf_vars":     ["wf_vars", "general"],
        "utils_array": ["utils_array", "general"],
        "datetime":    ["datetime", "general"],
        "string_ops":  ["string_ops", "general"],
        "algorithms":  ["general"],
    }
    values = framework_map.get(framework_hint, ["general"])
    return Filter(must=[FieldCondition(key="framework", match=MatchAny(any=values))])


def _load_bm25_encoder():
    if not _BM25_VOCAB_PATH.exists():
        logger.info("BM25 vocab not found at %s — sparse search disabled.", _BM25_VOCAB_PATH)
        return None
    try:
        with open(_BM25_VOCAB_PATH, "rb") as f:
            encoder = pickle.load(f)
        logger.info("BM25 encoder loaded from %s", _BM25_VOCAB_PATH)
        return encoder
    except Exception as exc:
        logger.warning("Failed to load BM25 encoder: %s", exc)
        return None
