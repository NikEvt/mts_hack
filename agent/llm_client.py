"""
HTTP-клиент для Ollama API.

Инкапсулирует детали протокола (эндпоинты, формат payload, таймауты)
и предоставляет минимальный интерфейс, нужный агенту:
  - проверить, что модель загружена
  - выполнить chat-запрос
"""

import httpx

from config import AgentConfig


# Таймаут соединения и обычных запросов (не генерации).
_CONNECT_TIMEOUT_SECONDS = 10
# Таймаут чтения ответа при генерации. Первый запрос включает загрузку модели
# в память (cold start), что может занимать несколько минут на CPU.
_GENERATION_READ_TIMEOUT_SECONDS = 600
# Таймаут прогревочного запроса при старте (модель грузится с нуля).
_WARMUP_TIMEOUT_SECONDS = 600

_GENERATION_TIMEOUT = httpx.Timeout(
    connect=_CONNECT_TIMEOUT_SECONDS,
    read=_GENERATION_READ_TIMEOUT_SECONDS,
    write=_CONNECT_TIMEOUT_SECONDS,
    pool=_CONNECT_TIMEOUT_SECONDS,
)


class ModelNotReadyError(Exception):
    """Модель не найдена в Ollama или сам сервис недоступен."""


class OllamaClient:
    """Тонкая обёртка над Ollama REST API (/api/chat, /api/tags).

    Использует один долгоживущий AsyncClient для переиспользования
    HTTP keep-alive соединений между запросами агентского цикла.
    """

    def __init__(self, config: AgentConfig) -> None:
        self._config = config
        self._http = httpx.AsyncClient(
            base_url=config.ollama_host,
            timeout=_GENERATION_TIMEOUT,
        )

    async def close(self) -> None:
        """Закрывает HTTP-соединение. Вызывается при shutdown приложения."""
        await self._http.aclose()

    async def ensure_model_ready(self) -> None:
        """Проверяет доступность Ollama и наличие нужной модели.

        Raises:
            ModelNotReadyError: если Ollama не отвечает или модель не скачана.
        """
        try:
            response = await self._http.get("/api/tags")
            response.raise_for_status()
        except httpx.ConnectError:
            raise ModelNotReadyError(
                f"Ollama недоступна по адресу {self._config.ollama_host}. "
                "Убедитесь, что сервис запущен."
            )
        except httpx.HTTPStatusError as exc:
            raise ModelNotReadyError(f"Ollama вернула ошибку: {exc}") from exc

        available_models = [m["name"] for m in response.json().get("models", [])]
        if not self._is_model_present(available_models):
            names = ", ".join(available_models) or "—"
            raise ModelNotReadyError(
                f"Модель '{self._config.model}' не найдена в Ollama. "
                f"Доступные: {names}"
            )

        # Прогреваем модель: загружаем её в память до первого реального запроса,
        # чтобы cold start не приводил к таймауту при обработке пользовательских запросов.
        await self._warmup()

    async def chat(self, messages: list[dict], num_predict: int | None = None) -> tuple[str, dict]:
        """Отправляет диалог модели и возвращает (текст_ответа, метрики).

        Args:
            messages: список сообщений в формате Ollama
                      [{"role": "system"|"user"|"assistant", "content": "..."}]

        Returns:
            Кортеж (content, stats), где stats содержит:
              - eval_tokens    — количество сгенерированных токенов
              - prompt_tokens  — токены входного контекста
              - tokens_per_sec — скорость генерации
              - gen_time_s     — чистое время генерации (сек)
        """
        payload = {
            "model": self._config.model,
            "messages": messages,
            "stream": False,
            "options": {
                "num_ctx":        self._config.num_ctx,
                "num_predict":    num_predict if num_predict is not None else self._config.num_predict,
                "temperature":    self._config.temperature,
                "top_p":          self._config.top_p,
                "repeat_penalty": self._config.repeat_penalty,
            },
        }

        response = await self._http.post("/api/chat", json=payload)

        if response.status_code == 500:
            # Ollama возвращает 500 когда модель не помещается в память.
            # Читаем тело ответа, чтобы передать осмысленное сообщение.
            try:
                detail = response.json().get("error", response.text)
            except Exception:
                detail = response.text
            raise ModelNotReadyError(
                f"Ollama не смогла загрузить модель '{self._config.model}': {detail}"
            )

        response.raise_for_status()

        data = response.json()
        content = data["message"]["content"]
        stats = _parse_generation_stats(data)

        return content, stats

    # ── Приватные методы ──────────────────────────────────────────────────────

    async def _warmup(self) -> None:
        """Загружает модель в память Ollama минимальным запросом.

        Ollama держит модель в памяти после первого запроса, поэтому
        последующие вызовы не тратят время на cold start.
        """
        payload = {
            "model": self._config.model,
            "messages": [{"role": "user", "content": "hi"}],
            "stream": False,
            "options": {"num_predict": 1},
        }
        warmup_timeout = httpx.Timeout(
            connect=_CONNECT_TIMEOUT_SECONDS,
            read=_WARMUP_TIMEOUT_SECONDS,
            write=_CONNECT_TIMEOUT_SECONDS,
            pool=_CONNECT_TIMEOUT_SECONDS,
        )
        response = await self._http.post("/api/chat", json=payload, timeout=warmup_timeout)
        response.raise_for_status()

    def _is_model_present(self, available: list[str]) -> bool:
        """Проверяет наличие модели с учётом сокращённых имён.

        Ollama может хранить тег как "model:tag" или "model:latest".
        Считаем модель найденной, если полное имя совпадает точно
        или prefix до ':' совпадает с prefix нужной модели.
        """
        model = self._config.model
        model_base = model.split(":")[0]
        return any(
            m == model or m.startswith(model_base + ":")
            for m in available
        )


# ── Вспомогательные функции ───────────────────────────────────────────────────


def _parse_generation_stats(ollama_response: dict) -> dict:
    """Извлекает метрики генерации из ответа Ollama."""
    eval_count = ollama_response.get("eval_count", 0)
    eval_duration_ns = ollama_response.get("eval_duration", 0)
    prompt_count = ollama_response.get("prompt_eval_count", 0)
    total_duration_ns = ollama_response.get("total_duration", 0)

    gen_time_s = eval_duration_ns / 1e9 if eval_duration_ns > 0 else 0.0
    tokens_per_sec = eval_count / gen_time_s if gen_time_s > 0 else 0.0

    return {
        "eval_tokens":    eval_count,
        "prompt_tokens":  prompt_count,
        "tokens_per_sec": round(tokens_per_sec, 1),
        "gen_time_s":     round(gen_time_s, 3),
        "total_time_s":   round(total_duration_ns / 1e9, 3),
    }
