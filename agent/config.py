"""
Конфигурация агента.

Источники значений (в порядке приоритета):
  1. Переменные окружения (задаются в docker-compose.yml)
  2. model_config.yml (значения по умолчанию для разработки)

Такой подход позволяет запускать сервис локально без env-переменных
и переопределять параметры в production без пересборки образа.
"""

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml


_CONFIG_PATH = Path(__file__).parent / "model_config.yml"


@dataclass(frozen=True)
class AgentConfig:
    """Иммутабельный конфиг агента. Создаётся один раз при старте приложения."""

    # Ollama
    model: str
    ollama_host: str

    # Параметры генерации (фиксированы требованиями жюри)
    num_ctx: int
    num_predict: int
    temperature: float
    top_p: float
    repeat_penalty: float

    # Agent loop
    max_retries: int
    sandbox_timeout_ms: int

    # Внутренний sandbox-сервис
    sandbox_host: str

    # Промпты
    system_prompt: str
    few_shot_prompt: str
    fix_prompt_template: str
    review_system_prompt: str
    review_prompt_template: str
    review_fix_prompt_template: str
    review_num_predict: int

    # RAG
    rag_enabled: bool = False
    qdrant_url: str = "http://localhost:6333"
    qdrant_collection: str = "lua_rag"
    embedding_model: str = "BAAI/bge-small-en-v1.5"
    embedding_device: str = "cpu"
    rag_top_k: int = 5
    rag_score_threshold: float = 0.45

    # Clarification agent / session loop (агентность)
    agentic_enabled: bool = True
    session_ttl_seconds: int = 900
    clarification_system_prompt: str = ""
    clarification_prompt_template: str = ""
    clarification_num_predict: int = 64


def load_config() -> AgentConfig:
    """Читает model_config.yml и применяет env-переменные поверх.

    Raises:
        FileNotFoundError: если model_config.yml не найден.
        KeyError: если в YAML отсутствует обязательное поле.
    """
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
        max_retries=int(raw.get("max_retries", 3)),
        sandbox_timeout_ms=int(raw.get("sandbox_timeout_ms", 5000)),
        sandbox_host=os.getenv("SANDBOX_HOST", "http://lua-sandbox:8081"),
        system_prompt=prompts.get("system", "").strip(),
        few_shot_prompt=prompts.get("few_shot", "").strip(),
        fix_prompt_template=prompts.get("fix", "").strip(),
        review_system_prompt=prompts.get("review_system", "").strip(),
        review_prompt_template=prompts.get("review", "").strip(),
        review_fix_prompt_template=prompts.get("review_fix", "").strip(),
        review_num_predict=int(raw.get("review_num_predict", 128)),
        agentic_enabled=_parse_bool(os.getenv("AGENTIC_ENABLED", str(raw.get("agentic_enabled", False)))),
        session_ttl_seconds=int(raw.get("session_ttl_seconds", 900)),
        clarification_system_prompt=prompts.get("clarification_system", "").strip(),
        clarification_prompt_template=prompts.get("clarification", "").strip(),
        clarification_num_predict=int(raw.get("clarification_num_predict", 64)),
        rag_enabled=_parse_bool(os.getenv("RAG_ENABLED", str(rag.get("enabled", False)))),
        qdrant_url=os.getenv("QDRANT_URL", rag.get("qdrant_url", "http://localhost:6333")),
        qdrant_collection=rag.get("collection", "lua_rag"),
        embedding_model=rag.get("embedding_model", "BAAI/bge-small-en-v1.5"),
        embedding_device=rag.get("embedding_device", "cpu"),
        rag_top_k=int(rag.get("top_k", 5)),
        rag_score_threshold=float(rag.get("score_threshold", 0.45)),
    )


def _parse_bool(val: str) -> bool:
    return str(val).lower() not in ("false", "0", "no", "")


def _load_yaml(path: Path) -> dict[str, Any]:
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)
