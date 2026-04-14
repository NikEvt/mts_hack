"""
Конфигурация агента.

Единая точка настройки — model_config.yml. Все параметры ниже читаются
из этого файла; env-переменные переопределяют только ключевые значения
(MODEL_NAME, OLLAMA_HOST, SANDBOX_HOST, LOG_LEVEL, RAG_ENABLED, QDRANT_URL, AGENTIC_ENABLED).
"""

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml


_CONFIG_PATH = Path(__file__).parent / "model_config.yml"


@dataclass(frozen=True)
class AgentConfig:
    # Ollama
    model: str
    ollama_host: str

    # Параметры генерации
    num_ctx: int
    num_predict: int
    temperature: float
    top_p: float
    repeat_penalty: float

    # Рантайм
    log_level: str
    sandbox_host: str
    sandbox_timeout_ms: int

    # Agent loop
    agentic_enabled: bool
    session_ttl_seconds: int
    max_retries: int
    max_continuations: int
    review_num_predict: int
    clarification_num_predict: int

    # Качество генерации
    chunk_max_lines: int

    # RAG
    rag_enabled: bool
    qdrant_url: str
    qdrant_collection: str
    embedding_model: str
    embedding_device: str
    rag_top_k: int
    rag_score_threshold: float
    rag_token_budget: int

    # Промпты
    system_prompt: str
    few_shot_prompt: str
    fix_prompt_template: str
    review_system_prompt: str
    review_prompt_template: str
    review_fix_prompt_template: str
    clarification_system_prompt: str
    clarification_prompt_template: str


def load_config() -> AgentConfig:
    """Читает model_config.yml и применяет env-переменные поверх."""
    raw = _load_yaml(_CONFIG_PATH)
    prompts = raw.get("prompts", {})
    rag = raw.get("rag", {})

    return AgentConfig(
        model=os.getenv("MODEL_NAME", raw["model"]),
        ollama_host=os.getenv("OLLAMA_HOST", raw["ollama_host"]),
        num_ctx=int(raw.get("num_ctx", 4096)),
        num_predict=int(raw.get("num_predict", 256)),
        temperature=float(raw.get("temperature", 0.1)),
        top_p=float(raw.get("top_p", 0.9)),
        repeat_penalty=float(raw.get("repeat_penalty", 1.1)),
        log_level=os.getenv("LOG_LEVEL", raw.get("log_level", "INFO")),
        sandbox_host=os.getenv("SANDBOX_HOST", raw.get("sandbox_host", "http://localhost:8081")),
        sandbox_timeout_ms=int(raw.get("sandbox_timeout_ms", 5000)),
        agentic_enabled=_parse_bool(os.getenv("AGENTIC_ENABLED", str(raw.get("agentic_enabled", False)))),
        session_ttl_seconds=int(raw.get("session_ttl_seconds", 900)),
        max_retries=int(raw.get("max_retries", 3)),
        max_continuations=int(raw.get("max_continuations", 2)),
        review_num_predict=int(raw.get("review_num_predict", 128)),
        clarification_num_predict=int(raw.get("clarification_num_predict", 64)),
        chunk_max_lines=int(raw.get("chunk_max_lines", 30)),
        rag_enabled=_parse_bool(os.getenv("RAG_ENABLED", str(rag.get("enabled", False)))),
        qdrant_url=os.getenv("QDRANT_URL", rag.get("qdrant_url", "http://localhost:6333")),
        qdrant_collection=rag.get("collection", "lua_rag"),
        embedding_model=rag.get("embedding_model", "BAAI/bge-small-en-v1.5"),
        embedding_device=rag.get("embedding_device", "cpu"),
        rag_top_k=int(rag.get("top_k", 5)),
        rag_score_threshold=float(rag.get("score_threshold", 0.45)),
        rag_token_budget=int(rag.get("token_budget", 2000)),
        system_prompt=prompts.get("system", "").strip(),
        few_shot_prompt=prompts.get("few_shot", "").strip(),
        fix_prompt_template=prompts.get("fix", "").strip(),
        review_system_prompt=prompts.get("review_system", "").strip(),
        review_prompt_template=prompts.get("review", "").strip(),
        review_fix_prompt_template=prompts.get("review_fix", "").strip(),
        clarification_system_prompt=prompts.get("clarification_system", "").strip(),
        clarification_prompt_template=prompts.get("clarification", "").strip(),
    )


def _parse_bool(val: str) -> bool:
    return str(val).lower() not in ("false", "0", "no", "")


def _load_yaml(path: Path) -> dict[str, Any]:
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)
