"""
Offline corpus indexer: chunk → embed → upsert to Qdrant.

Usage:
    python -m rag.indexer --corpus ./rag/corpus --collection lua_rag
    python -m rag.indexer --corpus ./rag/corpus --fit-bm25  # also build BM25 vocab

Idempotent: points are identified by a deterministic UUID5 based on
(source, path, symbol, start_line). Re-running is safe.
"""

from __future__ import annotations

import argparse
import hashlib
import logging
import os
import pickle
import sys
import uuid
from dataclasses import dataclass
from pathlib import Path

# Add agent/ to path when run as __main__
_AGENT_DIR = Path(__file__).resolve().parent.parent
if str(_AGENT_DIR) not in sys.path:
    sys.path.insert(0, str(_AGENT_DIR))

from rag.chunker import Chunk, LuaChunker  # noqa: E402
from rag.embedder import Embedder  # noqa: E402

logger = logging.getLogger(__name__)

_BM25_VOCAB_PATH = Path(__file__).parent / "bm25_vocab.pkl"

# Framework inference rules: (framework_tag, list_of_substring_patterns)
_FRAMEWORK_RULES: list[tuple[str, list[str]]] = [
    ("wf_vars",    ["wf.vars", "wf.initVariables", "initVariables"]),
    ("utils_array", ["_utils.array", "_utils"]),
    ("datetime",   ["os.time", "os.date", "timestamp", "ISO", "date", "time"]),
    ("string_ops", ["string.", "string.format", "string.find", "string.sub"]),
]


@dataclass
class IndexStats:
    total_chunks: int = 0
    upserted: int = 0
    skipped: int = 0
    errors: int = 0


def index_corpus(
    corpus_dir: str,
    collection_name: str = "lua_rag",
    qdrant_url: str = "http://localhost:6333",
    embedder: Embedder | None = None,
    batch_size: int = 64,
    metadata_defaults: dict | None = None,
    fit_bm25: bool = False,
) -> IndexStats:
    """Index all .lua and .md files under corpus_dir into Qdrant.

    Args:
        corpus_dir:        Root directory containing Lua / Markdown corpus files.
        collection_name:   Qdrant collection to upsert into (created if missing).
        qdrant_url:        Qdrant base URL.
        embedder:          Embedder instance. Created with defaults if None.
        batch_size:        Embedding batch size.
        metadata_defaults: Extra payload fields applied to every chunk.
        fit_bm25:          If True, also build and save BM25 encoder vocab.
    """
    try:
        from qdrant_client import QdrantClient  # type: ignore
        from qdrant_client.models import (  # type: ignore
            Distance, VectorParams, SparseVectorParams, SparseIndexParams,
            PointStruct, VectorsConfig, SparseVectorsConfig,
        )
    except ImportError as exc:
        raise ImportError("qdrant-client is required. pip install qdrant-client") from exc

    if embedder is None:
        embedder = Embedder()

    client = QdrantClient(url=qdrant_url)
    stats = IndexStats()

    # Ensure collection exists
    _ensure_collection(client, collection_name)

    # Discover files
    corpus_path = Path(corpus_dir)
    lua_files = list(corpus_path.rglob("*.lua"))
    md_files = list(corpus_path.rglob("*.md"))
    all_files = lua_files + md_files
    logger.info("Found %d files (%d Lua, %d Markdown).", len(all_files), len(lua_files), len(md_files))

    chunker = LuaChunker()
    all_chunks: list[tuple[Chunk, dict]] = []  # (chunk, metadata)

    for file_path in all_files:
        rel_path = str(file_path.relative_to(corpus_path))
        try:
            chunks = chunker.chunk_file(str(file_path))
        except Exception as exc:
            logger.warning("Failed to chunk %s: %s", file_path, exc)
            stats.errors += 1
            continue

        # Safety net: if chunker returned nothing, index the whole file as one chunk
        if not chunks:
            logger.info("No chunks from %s — indexing whole file as fallback.", rel_path)
            raw = file_path.read_text(encoding="utf-8", errors="replace").strip()
            if len(raw) >= 20:
                from rag.chunker import Chunk as _Chunk
                chunks = [_Chunk(
                    text=raw[:1500],
                    symbol="<file>",
                    kind="function",
                    source_path=str(file_path),
                    start_line=1,
                    end_line=raw.count("\n") + 1,
                )]

        for chunk in chunks:
            meta = _build_metadata(chunk, rel_path, metadata_defaults or {})
            all_chunks.append((chunk, meta))

    stats.total_chunks = len(all_chunks)
    logger.info("Total chunks to index: %d", stats.total_chunks)

    if not all_chunks:
        return stats

    # Embed in batches
    texts = [c.text for c, _ in all_chunks]
    logger.info("Embedding %d chunks …", len(texts))
    dense_vecs = embedder.embed_batch(texts, batch_size=batch_size)

    # Build and save BM25 encoder if requested
    sparse_vecs: list[dict | None] = [None] * len(all_chunks)
    if fit_bm25:
        bm25_encoder = _fit_and_save_bm25(texts)
        if bm25_encoder:
            encoded = bm25_encoder.encode_documents(texts)
            sparse_vecs = [
                {"indices": e.indices.tolist(), "values": e.values.tolist()}
                for e in encoded
            ]

    # Upsert to Qdrant
    points = []
    for i, ((chunk, meta), dense_vec) in enumerate(zip(all_chunks, dense_vecs)):
        point_id = _chunk_uuid(meta["source"], meta["path"], meta["symbol"], meta["start_line"])
        vectors: dict = {"dense": dense_vec}
        sv = sparse_vecs[i]
        if sv:
            from qdrant_client.models import SparseVector  # type: ignore
            vectors["bm25"] = SparseVector(indices=sv["indices"], values=sv["values"])

        payload = {**meta, "text": chunk.text}
        points.append(PointStruct(id=str(point_id), vector=vectors, payload=payload))

    # Upsert in batches of batch_size
    for i in range(0, len(points), batch_size):
        batch = points[i: i + batch_size]
        try:
            client.upsert(collection_name=collection_name, points=batch, wait=True)
            stats.upserted += len(batch)
        except Exception as exc:
            logger.error("Upsert batch %d failed: %s", i // batch_size, exc)
            stats.errors += len(batch)

    logger.info("Done. upserted=%d errors=%d", stats.upserted, stats.errors)
    return stats


# ── Helpers ───────────────────────────────────────────────────────────────────

def _ensure_collection(client, name: str) -> None:
    try:
        from qdrant_client.models import (  # type: ignore
            Distance, VectorParams, SparseVectorParams, SparseIndexParams,
        )
        existing = [c.name for c in client.get_collections().collections]
        if name not in existing:
            client.create_collection(
                collection_name=name,
                vectors_config={
                    "dense": VectorParams(size=384, distance=Distance.COSINE),
                },
                sparse_vectors_config={
                    "bm25": SparseVectorParams(index=SparseIndexParams()),
                },
            )
            logger.info("Created Qdrant collection %r.", name)
        else:
            logger.info("Collection %r already exists.", name)
    except Exception as exc:
        logger.warning("Could not ensure collection: %s", exc)


def _build_metadata(chunk: Chunk, rel_path: str, defaults: dict) -> dict:
    # Infer framework from symbol + text
    framework = "general"
    combined = (chunk.symbol + " " + chunk.text[:200]).lower()
    for fw, patterns in _FRAMEWORK_RULES:
        if any(p.lower() in combined for p in patterns):
            framework = fw
            break

    # Infer source label from file path
    source = defaults.get("source") or _infer_source(rel_path)

    meta = {
        "source": source,
        "repo": defaults.get("repo", ""),
        "path": rel_path,
        "symbol": chunk.symbol,
        "kind": chunk.kind,
        "framework": framework,
        "lua_version": defaults.get("lua_version", "5.2"),
        "tags": defaults.get("tags", []),
        "license": defaults.get("license", "internal"),
        "start_line": chunk.start_line,
        "end_line": chunk.end_line,
    }
    return meta


def _infer_source(rel_path: str) -> str:
    parts = Path(rel_path).parts
    if parts:
        return parts[0].replace("_", "-")
    return "corpus"


def _chunk_uuid(source: str, path: str, symbol: str, start_line: int) -> uuid.UUID:
    key = f"{source}:{path}:{symbol}:{start_line}"
    digest = hashlib.sha1(key.encode()).digest()[:16]
    return uuid.UUID(bytes=digest, version=5)


def _fit_and_save_bm25(texts: list[str]):
    try:
        from fastembed.sparse.bm25 import Bm25  # type: ignore
        encoder = Bm25("Qdrant/bm25")
        # Warm up — fit is done lazily on first encode call
        list(encoder.encode(texts[:1]))
        with open(_BM25_VOCAB_PATH, "wb") as f:
            pickle.dump(encoder, f)
        logger.info("BM25 encoder saved to %s", _BM25_VOCAB_PATH)
        return encoder
    except Exception as exc:
        logger.warning("BM25 fitting failed: %s", exc)
        return None


# ── CLI ───────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    parser = argparse.ArgumentParser(description="Index Lua corpus into Qdrant")
    parser.add_argument("--corpus", default="./rag/corpus", help="Corpus directory")
    parser.add_argument("--collection", default="lua_rag", help="Qdrant collection name")
    parser.add_argument("--qdrant-url", default=os.getenv("QDRANT_URL", "http://localhost:6333"))
    parser.add_argument("--embedding-model", default="BAAI/bge-small-en-v1.5")
    parser.add_argument("--device", default="cpu")
    parser.add_argument("--batch-size", type=int, default=64)
    parser.add_argument("--fit-bm25", action="store_true", help="Build and save BM25 vocab")
    args = parser.parse_args()

    emb = Embedder(model_name=args.embedding_model, device=args.device)
    stats = index_corpus(
        corpus_dir=args.corpus,
        collection_name=args.collection,
        qdrant_url=args.qdrant_url,
        embedder=emb,
        batch_size=args.batch_size,
        fit_bm25=args.fit_bm25,
    )
    print(f"total={stats.total_chunks}  upserted={stats.upserted}  errors={stats.errors}")
