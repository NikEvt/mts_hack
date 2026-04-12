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


def load_config() -> AgentConfig:
    """Читает model_config.yml и применяет env-переменные поверх.

    Raises:
        FileNotFoundError: если model_config.yml не найден.
        KeyError: если в YAML отсутствует обязательное поле.
    """
    raw = _load_yaml(_CONFIG_PATH)
    prompts = raw.get("prompts", {})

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
    )


def _load_yaml(path: Path) -> dict:
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)
