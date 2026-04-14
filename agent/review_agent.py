"""
ReviewAgent — агент-ревьюер сгенерированного Lua-кода.

Принимает исходную задачу и готовый код, спрашивает LLM:
«Решает ли этот код задачу?» и возвращает структурированный результат.

Используется в AgentLoop после прохождения sandbox-валидации.
"""

from __future__ import annotations

import logging
import re
from typing import TYPE_CHECKING

import httpx

if TYPE_CHECKING:
    from config import AgentConfig
    from llm_client import OllamaClient

logger = logging.getLogger(__name__)

_APPROVED_RE = re.compile(r"^\s*APPROVED\b", re.IGNORECASE | re.MULTILINE)
_REJECTED_RE = re.compile(r"^\s*REJECTED\b", re.IGNORECASE | re.MULTILINE)


def _parse_review_response(raw: str) -> "ReviewResult":
    """Разбирает ответ ревьюера в структурированный результат.

    Ищет APPROVED/REJECTED по всем строкам ответа (не только первой),
    так как модель может начать с рассуждений перед вердиктом.
    При неопределённом ответе → REJECTED (безопаснее, чем пропустить плохой код).
    """
    approved_m = _APPROVED_RE.search(raw)
    rejected_m = _REJECTED_RE.search(raw)

    # Если оба маркера — приоритет у того, что стоит раньше в тексте
    if approved_m and (not rejected_m or approved_m.start() < rejected_m.start()):
        logger.info("ReviewAgent: APPROVED")
        return ReviewResult(is_approved=True)

    if rejected_m:
        # Комментарии — всё, что идёт после строки REJECTED
        comments = raw[rejected_m.end():].strip()
        comments_oneline = " | ".join(
            line.strip() for line in comments.splitlines() if line.strip()
        )
        logger.info("ReviewAgent: REJECTED — %s", comments_oneline[:300])
        return ReviewResult(is_approved=False, comments=comments or raw.strip())

    # Нет явного маркера → по умолчанию REJECTED
    logger.warning("ReviewAgent: вердикт не найден в ответе, считаем REJECTED. Ответ: %s", raw[:200])
    return ReviewResult(is_approved=False, comments=raw.strip())


class ReviewResult:
    """Результат проверки кода агентом-ревьюером."""

    def __init__(self, is_approved: bool, comments: str = "") -> None:
        self.is_approved = is_approved
        self.comments = comments


class ReviewAgent:
    """Проверяет соответствие сгенерированного Lua-кода поставленной задаче.

    Args:
        llm:    клиент Ollama — тот же, что использует основной агент.
        config: конфигурация агента (берёт review_prompt_template).
    """

    def __init__(self, llm: "OllamaClient", config: "AgentConfig") -> None:
        self._llm = llm
        self._config = config

    async def review(self, user_prompt: str, code: str) -> ReviewResult:
        """Запрашивает у LLM оценку кода относительно задачи.

        Ожидает ответ вида:
          APPROVED               — код решает задачу
          REJECTED               — код не решает задачу
          <замечания на следующих строках>

        При любой ошибке коммуникации возвращает одобрение
        (graceful degradation: лучше вернуть код, чем зависнуть).

        Args:
            user_prompt: оригинальная задача пользователя.
            code:        сгенерированный Lua-код после sandbox-валидации.

        Returns:
            ReviewResult с флагом is_approved и текстом замечаний при отклонении.
        """
        messages = []
        if self._config.review_system_prompt:
            messages.append({"role": "system", "content": self._config.review_system_prompt})
        messages.append({"role": "user", "content": self._config.review_prompt_template.format(
            task=user_prompt,
            code=code,
        )})

        try:
            raw_response, _ = await self._llm.chat(messages, num_predict=self._config.review_num_predict)
        except (httpx.HTTPError, httpx.TimeoutException, OSError) as exc:
            logger.warning("ReviewAgent: ошибка при обращении к LLM (%s). Пропускаем ревью.", exc)
            return ReviewResult(is_approved=True)

        return _parse_review_response(raw_response)
