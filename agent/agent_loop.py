"""
Агентский цикл: генерация → валидация → ревью → исправление.

1. Нормализуем запрос и получаем релевантные RAG-чанки.
2. Строим prompt из системного контекста, RAG-чанков, few-shot примеров и задачи.
3. Просим LLM сгенерировать Lua-код.
4. Валидируем синтаксис (tree-sitter in-process, затем Lua-sandbox).
5. Если sandbox прошёл — запускаем ReviewAgent.
6. При ошибке или отклонении — повторяем до max_retries раз.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

import httpx

from code_parser import extract_lua_code
from config import AgentConfig
from llm_client import OllamaClient
from rag.ts_validator import ts_check_syntax
from review_agent import ReviewAgent, ReviewResult

if TYPE_CHECKING:
    from rag.retriever import HybridRetriever

logger = logging.getLogger(__name__)

_PROMPTS_DIR = Path(__file__).parent / "prompts"


@dataclass
class SessionContext:
    """Снимок сессии для передачи в AgentLoop.generate()."""

    original_prompt: str
    clarifications: list[tuple[str, str]] = field(default_factory=list)
    feedback_history: list[str] = field(default_factory=list)
    iteration: int = 1


class SandboxValidationResult:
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

        if retriever is not None:
            from rag.query_normaliser import QueryNormaliser
            self._normaliser = QueryNormaliser()
        else:
            self._normaliser = None

    async def generate(self, user_prompt: str, session_context: SessionContext | None = None) -> str:
        """Генерирует Lua-код. Возвращает последний вариант даже при исчерпании попыток."""
        messages = await self._build_initial_messages(user_prompt, session_context)
        system_message = messages[0]
        last_code = ""

        for attempt in range(1, self._config.max_retries + 1):
            logger.info("Попытка генерации %d/%d", attempt, self._config.max_retries)

            raw_response, stats = await self._llm.chat(messages)
            logger.debug("Метрики генерации: %s", stats)

            code = extract_lua_code(raw_response)
            if not code.strip():
                logger.warning("Попытка %d: LLM вернул пустой код.", attempt)
                continue
            last_code = code

            sandbox_result = await self._validate_in_sandbox(code)
            if not sandbox_result.is_valid:
                logger.info("Sandbox: ошибка (попытка %d): line=%s — %s", attempt, sandbox_result.error_line, sandbox_result.error_message)
                if attempt < self._config.max_retries:
                    messages = self._build_fix_messages(system_message, user_prompt, sandbox_result)
                continue

            if self._reviewer is None:
                return code

            review = await self._reviewer.review(user_prompt, code)
            if review.is_approved:
                logger.info("Код одобрен ревьюером на попытке %d", attempt)
                return code

            logger.info("Ревью отклонено (попытка %d): %s", attempt, review.comments)
            if attempt < self._config.max_retries:
                messages = self._build_review_fix_messages(system_message, user_prompt, review, last_code)

        logger.warning("Исчерпаны все %d попытки. Возвращаем последний вариант.", self._config.max_retries)
        return last_code

    async def _build_initial_messages(
        self,
        user_prompt: str,
        session_context: SessionContext | None = None,
    ) -> list[dict]:
        chunks = []
        task_type = ""
        if self._retriever is not None and self._normaliser is not None:
            try:
                query = self._normaliser.normalise(user_prompt)
                task_type = query.task_type
                chunks = await self._retriever.retrieve(query)
                if chunks:
                    logger.info("RAG: retrieved %d chunks (task_type=%r).", len(chunks), task_type)
            except Exception as exc:
                logger.warning("RAG retrieval error (%s). Falling back to static prompt.", exc)
        elif self._normaliser is not None:
            try:
                query = self._normaliser.normalise(user_prompt)
                task_type = query.task_type
            except Exception:
                pass

        system_content = _build_system_prompt(self._config, chunks, task_type)
        user_content = _build_user_content(user_prompt, session_context)

        messages = [
            {"role": "system", "content": system_content},
            {"role": "user",   "content": user_content},
        ]
        _log_messages(logger, messages)
        return messages

    def _build_fix_messages(
        self,
        system_message: dict,
        user_prompt: str,
        validation: SandboxValidationResult,
    ) -> list[dict]:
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
        last_code: str = "",
    ) -> list[dict]:
        fix_context = self._config.review_fix_prompt_template.format(
            comments=review.comments,
            code=last_code,
        )
        messages = [
            system_message,
            {"role": "user", "content": f"{user_prompt}\n\n{fix_context}"},
        ]
        _log_messages(logger, messages)
        return messages

    async def _validate_in_sandbox(self, code: str) -> SandboxValidationResult:
        """Валидирует синтаксис через tree-sitter (быстро), затем через Lua-sandbox."""
        ts_result = ts_check_syntax(code)
        if not ts_result.is_valid:
            logger.info("tree-sitter: синтаксическая ошибка line=%s — %s", ts_result.error_line, ts_result.error_message)
            return SandboxValidationResult.failure(message=ts_result.error_message, line=ts_result.error_line)

        sandbox_url = f"{self._config.sandbox_host}/validate"
        try:
            response = await self._http.post(
                sandbox_url,
                json={"code": code},
                timeout=self._config.sandbox_timeout_ms / 1000,
            )
            response.raise_for_status()
        except httpx.ConnectError:
            logger.warning("Sandbox недоступен (%s) — синтаксис не проверен (degraded mode).", sandbox_url)
            return SandboxValidationResult.success()
        except httpx.HTTPStatusError as exc:
            logger.warning("Sandbox вернул HTTP-ошибку: %s — пропускаем валидацию.", exc)
            return SandboxValidationResult.success()

        data = response.json()
        if data.get("valid"):
            return SandboxValidationResult.success()

        error = data.get("error") or {}
        return SandboxValidationResult.failure(
            message=error.get("message", "unknown error"),
            line=error.get("line"),
        )


def _build_system_prompt(config: AgentConfig, chunks: list, task_type: str = "") -> str:
    """Собирает system prompt: правила + RAG-чанки + few-shot примеры."""
    retrieved_block = _format_chunks(chunks, config.chunk_max_lines) if chunks else ""

    if retrieved_block:
        rag_section = "## Relevant examples and API patterns:\n\n" + retrieved_block
        system_content = config.system_prompt.replace("{retrieved_context}", rag_section)
    else:
        system_content = config.system_prompt.replace("{retrieved_context}", "")

    system_content = system_content.rstrip()

    few_shot = _load_task_few_shot(task_type) or config.few_shot_prompt
    if few_shot:
        system_content += "\n\n" + few_shot

    system_content += "\n\nOutput ONLY valid Lua code. No explanations, no markdown, no comments unless essential."
    return system_content


def _load_task_few_shot(task_type: str) -> str:
    """Загружает few_shot_{task_type}.txt если файл существует."""
    if not task_type:
        return ""
    path = _PROMPTS_DIR / f"few_shot_{task_type}.txt"
    try:
        return path.read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        return ""


def _format_chunks(chunks: list, max_lines: int) -> str:
    """Форматирует retrieved-чанки; каждый обрезается до max_lines строк."""
    parts = []
    for chunk in chunks:
        header = f"-- Task: {chunk.symbol} [{chunk.kind}] | Source: {chunk.source}"
        lines = chunk.text.splitlines()
        body = "\n".join(lines[:max_lines]) + ("\n-- [truncated]" if len(lines) > max_lines else "")
        parts.append(header + "\n" + body)
    return "\n\n---\n\n".join(parts)


def _build_user_content(user_prompt: str, session_context: "SessionContext | None") -> str:
    if session_context is None:
        return user_prompt

    parts = [user_prompt]

    answered = [(q, a) for q, a in session_context.clarifications if a]
    if answered:
        qa_lines = "\n".join(f"Q: {q}\nA: {a}" for q, a in answered)
        parts.append(f"Clarifications provided by user:\n{qa_lines}")

    if session_context.feedback_history:
        fb_lines = "\n".join(f"- {fb}" for fb in session_context.feedback_history)
        parts.append(
            f"This is iteration {session_context.iteration}. "
            f"User feedback on previous attempt:\n{fb_lines}\n"
            f"Address all feedback points in the new code."
        )

    return "\n\n".join(parts)


def _log_messages(log: logging.Logger, messages: list[dict]) -> None:
    if not log.isEnabledFor(logging.DEBUG):
        return
    lines = ["=== PROMPT ==="]
    for msg in messages:
        lines.append(f"[{msg['role'].upper()}]\n{msg['content']}")
    lines.append("=== END PROMPT ===")
    log.debug("\n".join(lines))
