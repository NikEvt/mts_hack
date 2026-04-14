"""
Агентский цикл: генерация → валидация → ревью → исправление.

Реализует итерационный процесс:
  1. Нормализуем запрос и (если RAG включён) получаем релевантные сниппеты.
  2. Строим prompt из системного контекста, RAG-чанков, few-shot примеров и задачи.
  3. Просим LLM сгенерировать Lua-код.
  4. Отправляем код в Lua-sandbox для синтаксической валидации.
  5. Если sandbox прошёл — запускаем ReviewAgent: проверяет, что код решает задачу.
  6. Если ошибка или ревью отклонено — просим LLM исправить (до max_retries раз).
  7. Возвращаем лучший найденный вариант кода.

Sandbox и RAG намеренно опциональны: если сервис недоступен, агент
работает в degraded-режиме без соответствующего компонента.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

import httpx

from code_parser import extract_lua_code
from config import AgentConfig
from llm_client import OllamaClient
from review_agent import ReviewAgent, ReviewResult

if TYPE_CHECKING:
    from rag.retriever import HybridRetriever

logger = logging.getLogger(__name__)


class SandboxValidationResult:
    """Результат проверки кода в Lua-sandbox."""

    def __init__(self, is_valid: bool, error_message: str = "", error_line: int | None = None) -> None:
        self.is_valid = is_valid
        self.error_message = error_message
        self.error_line = error_line

    @classmethod
    def success(cls) -> "SandboxValidationResult":
        return cls(is_valid=True)

    @classmethod
    def failure(cls, message: str, line: int | None = None) -> "SandboxValidationResult":
        return cls(is_valid=False, error_message=message, error_line=line)


class AgentLoop:
    """Оркестрирует цикл генерации и валидации Lua-кода.

    Args:
        llm:       клиент Ollama для обращения к языковой модели.
        config:    иммутабельная конфигурация агента.
        http:      HTTP-клиент для запросов к Lua-sandbox.
        retriever: (опционально) RAG-ретривер. None = RAG отключён.
    """

    def __init__(
        self,
        llm: OllamaClient,
        config: AgentConfig,
        http: httpx.AsyncClient,
        retriever: "HybridRetriever | None" = None,
        reviewer: ReviewAgent | None = None,
    ) -> None:
        self._llm = llm
        self._config = config
        self._http = http
        self._retriever = retriever
        self._reviewer = reviewer

        # Lazy import to avoid hard dependency when RAG is disabled
        if retriever is not None:
            from rag.query_normaliser import QueryNormaliser
            self._normaliser = QueryNormaliser()
        else:
            self._normaliser = None

    async def generate(self, user_prompt: str) -> str:
        """Генерирует Lua-код по описанию задачи на естественном языке.

        Выполняет до max_retries попыток. При каждой неудачной попытке
        передаёт сообщение об ошибке обратно в модель для исправления.

        Args:
            user_prompt: задача пользователя на русском или английском.

        Returns:
            Строка с Lua-кодом. Всегда возвращает что-то — в худшем случае
            последний сгенерированный вариант.
        """
        messages = await self._build_initial_messages(user_prompt)
        system_message = messages[0]  # сохраняем для sliding window
        last_code = ""

        for attempt in range(1, self._config.max_retries + 1):
            logger.info("Попытка генерации %d/%d", attempt, self._config.max_retries)

            raw_response, stats = await self._llm.chat(messages)
            logger.debug("Метрики генерации: %s", stats)

            code = extract_lua_code(raw_response)
            last_code = code
            logger.info(
                "Код сгенерирован (попытка %d, %d симв.): %s",
                attempt, len(code),
                code.replace("\n", " ↩ ")[:160],
            )

            # Шаг 1: синтаксическая валидация через Lua-sandbox
            sandbox_result = await self._validate_in_sandbox(code)
            if not sandbox_result.is_valid:
                logger.info(
                    "Sandbox: ошибка (попытка %d): line=%s — %s",
                    attempt, sandbox_result.error_line, sandbox_result.error_message,
                )
                if attempt < self._config.max_retries:
                    messages = self._build_fix_messages(system_message, user_prompt, sandbox_result)
                continue

            # Шаг 2: ревью — проверяем, что код решает задачу
            if self._reviewer is None:
                logger.debug("ReviewAgent не подключён, пропускаем ревью.")
                return code

            review = await self._reviewer.review(user_prompt, code)
            if review.is_approved:
                logger.info("Код одобрен ревьюером на попытке %d", attempt)
                return code

            logger.info("Ревью отклонено (попытка %d): %s", attempt, review.comments)
            if attempt < self._config.max_retries:
                messages = self._build_review_fix_messages(system_message, user_prompt, review)

        logger.warning("Исчерпаны все %d попытки. Возвращаем последний вариант.", self._config.max_retries)
        return last_code

    # ── Построение сообщений ──────────────────────────────────────────────────

    async def _build_initial_messages(self, user_prompt: str) -> list[dict]:
        """Формирует начальный диалог: system (+ RAG chunks) + few-shot + задача."""
        chunks = []
        if self._retriever is not None and self._normaliser is not None:
            try:
                query = self._normaliser.normalise(user_prompt)
                chunks = await self._retriever.retrieve(query)
                if chunks:
                    logger.info("RAG: retrieved %d chunks for query.", len(chunks))
                else:
                    logger.debug("RAG: no chunks above threshold, using static prompt only.")
            except Exception as exc:
                logger.warning("RAG retrieval error (%s). Falling back to static prompt.", exc)

        system_content = _build_system_prompt(self._config, chunks)

        messages = [
            {"role": "system", "content": system_content},
            {"role": "user",   "content": user_prompt},
        ]
        _log_messages(logger, messages)
        return messages

    def _build_fix_messages(
        self,
        system_message: dict,
        user_prompt: str,
        validation: SandboxValidationResult,
    ) -> list[dict]:
        """Строит свежий диалог (sliding window) с контекстом ошибки sandbox.

        Не накапливает историю — каждый retry начинается с чистого листа,
        чтобы избежать роста контекста и context bleed от предыдущих попыток.
        """
        fix_context = self._config.fix_prompt_template.format(
            line=validation.error_line or "?",
            message=validation.error_message,
        )
        messages = [
            system_message,
            {"role": "user", "content": f"{user_prompt}\n\n{fix_context}"},
        ]
        _log_messages(logger, messages)
        return messages

    def _build_review_fix_messages(
        self,
        system_message: dict,
        user_prompt: str,
        review: ReviewResult,
    ) -> list[dict]:
        """Строит свежий диалог (sliding window) с комментариями ревьюера."""
        fix_context = self._config.review_fix_prompt_template.format(
            comments=review.comments,
        )
        messages = [
            system_message,
            {"role": "user", "content": f"{user_prompt}\n\n{fix_context}"},
        ]
        _log_messages(logger, messages)
        return messages

    # ── Валидация в sandbox ───────────────────────────────────────────────────

    async def _validate_in_sandbox(self, code: str) -> SandboxValidationResult:
        """Валидирует синтаксис кода через Lua-sandbox (LuaJ).

        Если sandbox недоступен — считаем код валидным (graceful degradation).
        """
        # Full LuaJ check via sandbox HTTP
        sandbox_url = f"{self._config.sandbox_host}/validate"
        try:
            response = await self._http.post(
                sandbox_url,
                json={"code": code},
                timeout=self._config.sandbox_timeout_ms / 1000,
            )
            response.raise_for_status()
        except httpx.ConnectError:
            logger.warning("Sandbox недоступен (%s). Пропускаем валидацию.", sandbox_url)
            return SandboxValidationResult.success()
        except httpx.HTTPStatusError as exc:
            logger.warning("Sandbox вернул ошибку: %s. Пропускаем валидацию.", exc)
            return SandboxValidationResult.success()

        data = response.json()
        if data.get("valid"):
            return SandboxValidationResult.success()

        error = data.get("error") or {}
        return SandboxValidationResult.failure(
            message=error.get("message", "unknown error"),
            line=error.get("line"),
        )


# ── Prompt assembly ──────────────────────────────────────────────────────────

def _build_system_prompt(config: AgentConfig, chunks: list) -> str:
    """Build the system prompt, optionally injecting RAG chunks.

    Structure:
      1. Static rules section (from config.system_prompt, with {retrieved_context} filled)
      2. Few-shot canonical examples (always present)
      3. Output instruction (always present)
    """
    retrieved_block = _format_chunks(chunks) if chunks else ""

    # config.system_prompt contains the {retrieved_context} placeholder;
    # replace it with the formatted block or remove it if no chunks.
    if retrieved_block:
        rag_section = "## Relevant examples and API patterns:\n\n" + retrieved_block
        system_content = config.system_prompt.replace("{retrieved_context}", rag_section)
    else:
        system_content = config.system_prompt.replace("{retrieved_context}", "")

    system_content = system_content.rstrip()

    if config.few_shot_prompt:
        system_content += "\n\n" + config.few_shot_prompt

    system_content += "\n\nOutput ONLY valid Lua code. No explanations, no markdown, no comments unless essential."
    return system_content


def _log_messages(log: logging.Logger, messages: list[dict]) -> None:
    """Выводит итоговый промпт в лог на уровне DEBUG."""
    if not log.isEnabledFor(logging.DEBUG):
        return
    lines = ["=== PROMPT ==="]
    for msg in messages:
        lines.append(f"[{msg['role'].upper()}]\n{msg['content']}")
    lines.append("=== END PROMPT ===")
    log.debug("\n".join(lines))


def _format_chunks(chunks: list) -> str:
    """Render retrieved chunks as Task/Code few-shot pairs."""
    parts = []
    for chunk in chunks:
        header = f"-- Task: {chunk.symbol} [{chunk.kind}] | Source: {chunk.source}"
        parts.append(header + "\n" + chunk.text)
    return "\n\n---\n\n".join(parts)
