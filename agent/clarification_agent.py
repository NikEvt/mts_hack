"""
ClarificationAgent — определяет, нужно ли задать уточняющий вопрос.

Вызывается один раз на первый запрос в сессии. Если промпт неоднозначен —
возвращает один конкретный вопрос. Если промпт понятен — CLEAR.

Структура зеркалит ReviewAgent: один LLM-вызов, парсинг по regex,
graceful degradation при любой ошибке (возвращаем needs_clarification=False,
чтобы никогда не блокировать генерацию).
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from typing import TYPE_CHECKING

import httpx

if TYPE_CHECKING:
    from config import AgentConfig
    from llm_client import OllamaClient

logger = logging.getLogger(__name__)

_CLEAR_RE = re.compile(r"^\s*CLEAR\b", re.IGNORECASE | re.MULTILINE)
_QUESTION_RE = re.compile(r"^\s*QUESTION:\s*(.+)", re.IGNORECASE | re.MULTILINE)


def _parse_clarification_response(raw: str) -> "ClarificationResult":
    """Разбирает ответ агента уточнения.

    Ожидает:
      CLEAR                           — задача понятна, генерируем сразу.
      QUESTION: <одно предложение>    — нужно уточнение.

    При неопределённом ответе → CLEAR (безопаснее генерировать, чем блокировать).
    """
    clear_m = _CLEAR_RE.search(raw)
    question_m = _QUESTION_RE.search(raw)

    if question_m and (not clear_m or question_m.start() < clear_m.start()):
        question = question_m.group(1).strip()
        logger.info("ClarificationAgent: QUESTION — %s", question[:200])
        return ClarificationResult(needs_clarification=True, question=question)

    if clear_m:
        logger.info("ClarificationAgent: CLEAR")
        return ClarificationResult(needs_clarification=False)

    # Нет явного маркера → по умолчанию CLEAR (не блокируем генерацию)
    logger.debug(
        "ClarificationAgent: маркер не найден, считаем CLEAR. Ответ: %s", raw[:200]
    )
    return ClarificationResult(needs_clarification=False)


@dataclass
class ClarificationResult:
    """Результат проверки однозначности задачи."""

    needs_clarification: bool
    question: str = ""


class ClarificationAgent:
    """Проверяет, нужно ли уточнение перед генерацией кода.

    Args:
        llm:    клиент Ollama — тот же, что использует основной агент.
        config: конфигурация (берёт clarification_*_prompt и clarification_num_predict).
    """

    def __init__(self, llm: "OllamaClient", config: "AgentConfig") -> None:
        self._llm = llm
        self._config = config

    async def check(self, user_prompt: str) -> ClarificationResult:
        """Определяет, неоднозначен ли промпт.

        При любой ошибке возвращает ClarificationResult(needs_clarification=False) —
        graceful degradation: лучше сгенерировать код сразу, чем зависнуть.

        Args:
            user_prompt: оригинальная задача пользователя.

        Returns:
            ClarificationResult с флагом needs_clarification и текстом вопроса.
        """
        if not self._config.clarification_prompt_template:
            # Промпт не настроен — пропускаем агент
            return ClarificationResult(needs_clarification=False)

        messages = []
        if self._config.clarification_system_prompt:
            messages.append({
                "role": "system",
                "content": self._config.clarification_system_prompt,
            })
        messages.append({
            "role": "user",
            "content": self._config.clarification_prompt_template.format(
                prompt=user_prompt
            ),
        })

        try:
            raw_response, _ = await self._llm.chat(
                messages,
                num_predict=self._config.clarification_num_predict,
            )
        except (httpx.HTTPError, httpx.TimeoutException, OSError) as exc:
            logger.warning(
                "ClarificationAgent: ошибка при обращении к LLM (%s). Пропускаем уточнение.",
                exc,
            )
            return ClarificationResult(needs_clarification=False)

        return _parse_clarification_response(raw_response)
