"""
Агентский цикл: генерация → валидация → исправление.

Реализует итерационный процесс:
  1. Строим prompt из системного контекста, few-shot примеров и задачи.
  2. Просим LLM сгенерировать Lua-код.
  3. Отправляем код в Lua-sandbox для синтаксической валидации.
  4. Если ошибка — просим LLM исправить (до max_retries раз).
  5. Возвращаем лучший найденный вариант кода.

Sandbox намеренно опциональный: если сервис недоступен, агент
возвращает код без валидации (graceful degradation).
"""

import logging

import httpx

from code_parser import extract_lua_code
from config import AgentConfig
from llm_client import OllamaClient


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
        llm: клиент Ollama для обращения к языковой модели.
        config: иммутабельная конфигурация агента.
        http: HTTP-клиент для запросов к Lua-sandbox.
               Передаётся снаружи для переиспользования соединений.
    """

    def __init__(self, llm: OllamaClient, config: AgentConfig, http: httpx.AsyncClient) -> None:
        self._llm = llm
        self._config = config
        self._http = http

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
        messages = self._build_initial_messages(user_prompt)
        last_code = ""

        for attempt in range(1, self._config.max_retries + 1):
            logger.info("Попытка генерации %d/%d", attempt, self._config.max_retries)

            raw_response, stats = await self._llm.chat(messages)
            logger.debug("Метрики генерации: %s", stats)

            code = extract_lua_code(raw_response)
            last_code = code

            validation = await self._validate_in_sandbox(code)
            if validation.is_valid:
                logger.info("Код прошёл валидацию на попытке %d", attempt)
                return code

            logger.info(
                "Ошибка валидации (попытка %d): line=%s — %s",
                attempt, validation.error_line, validation.error_message,
            )

            # Если это последняя попытка — не строим fix-сообщение впустую
            if attempt < self._config.max_retries:
                messages = self._build_fix_messages(
                    messages, raw_response, validation
                )

        logger.warning("Исчерпаны все %d попытки. Возвращаем последний вариант.", self._config.max_retries)
        return last_code

    # ── Построение сообщений ──────────────────────────────────────────────────

    def _build_initial_messages(self, user_prompt: str) -> list[dict]:
        """Формирует начальный диалог: system + few-shot + задача."""
        system_content = self._config.system_prompt
        if self._config.few_shot_prompt:
            system_content += "\n\n" + self._config.few_shot_prompt

        return [
            {"role": "system", "content": system_content},
            {"role": "user",   "content": user_prompt},
        ]

    def _build_fix_messages(
        self,
        previous_messages: list[dict],
        bad_code: str,
        validation: SandboxValidationResult,
    ) -> list[dict]:
        """Расширяет диалог: добавляет ответ модели и запрос на исправление."""
        fix_request = self._config.fix_prompt_template.format(
            line=validation.error_line or "?",
            message=validation.error_message,
            code=bad_code,
        )
        return previous_messages + [
            {"role": "assistant", "content": bad_code},
            {"role": "user",      "content": fix_request},
        ]

    # ── Валидация в sandbox ───────────────────────────────────────────────────

    async def _validate_in_sandbox(self, code: str) -> SandboxValidationResult:
        """Отправляет код в Lua-sandbox для синтаксической проверки.

        Если sandbox недоступен — считаем код валидным (graceful degradation),
        чтобы сервис работал даже без запущенного sandbox-контейнера.
        """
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
