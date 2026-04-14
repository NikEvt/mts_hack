"""HTTP-клиент для Ollama API."""

import logging

import httpx

from config import AgentConfig

logger = logging.getLogger(__name__)

_CONNECT_TIMEOUT = 10
_GENERATION_TIMEOUT = httpx.Timeout(connect=_CONNECT_TIMEOUT, read=600, write=_CONNECT_TIMEOUT, pool=_CONNECT_TIMEOUT)


class ModelNotReadyError(Exception):
    """Модель не найдена в Ollama или сам сервис недоступен."""


class OllamaClient:
    """Обёртка над Ollama REST API (/api/chat, /api/tags)."""

    def __init__(self, config: AgentConfig) -> None:
        self._config = config
        self._http = httpx.AsyncClient(base_url=config.ollama_host, timeout=_GENERATION_TIMEOUT)

    async def close(self) -> None:
        await self._http.aclose()

    async def ensure_model_ready(self) -> None:
        """Проверяет доступность Ollama, наличие модели и прогревает её."""
        try:
            response = await self._http.get("/api/tags")
            response.raise_for_status()
        except httpx.ConnectError:
            raise ModelNotReadyError(
                f"Ollama недоступна по адресу {self._config.ollama_host}. Убедитесь, что сервис запущен."
            )
        except httpx.HTTPStatusError as exc:
            raise ModelNotReadyError(f"Ollama вернула ошибку: {exc}") from exc

        available_models = [m["name"] for m in response.json().get("models", [])]
        if not self._is_model_present(available_models):
            names = ", ".join(available_models) or "—"
            raise ModelNotReadyError(
                f"Модель '{self._config.model}' не найдена в Ollama. Доступные: {names}"
            )

        await self._warmup()

    async def chat(self, messages: list[dict], num_predict: int | None = None) -> tuple[str, dict]:
        """Отправляет диалог модели. При done_reason=length догенерирует хвост.

        Returns:
            (content, stats) где stats содержит eval_tokens, prompt_tokens,
            tokens_per_sec, gen_time_s, done_reason, continuations.
        """
        full_text = ""
        current_messages = list(messages)
        combined_stats: dict = {}
        continuations = 0

        for attempt in range(self._config.max_continuations + 1):
            chunk_text, stats = await self._single_chat(current_messages, num_predict)
            full_text += chunk_text

            if not combined_stats:
                combined_stats = dict(stats)
            else:
                combined_stats["eval_tokens"] += stats.get("eval_tokens", 0)
                combined_stats["gen_time_s"] = round(combined_stats["gen_time_s"] + stats.get("gen_time_s", 0), 3)
                combined_stats["tokens_per_sec"] = stats.get("tokens_per_sec", 0)
                combined_stats["done_reason"] = stats.get("done_reason", "stop")

            if stats.get("done_reason") != "length":
                break

            if attempt == self._config.max_continuations:
                logger.warning("Continuation limit (%d) reached — returning truncated output.", self._config.max_continuations)
                break

            continuations += 1
            logger.info("done_reason=length: continuation %d/%d (chars so far: %d)", continuations, self._config.max_continuations, len(full_text))
            current_messages = current_messages + [
                {"role": "assistant", "content": chunk_text},
                {
                    "role": "user",
                    "content": (
                        "Continue exactly from where the code was cut off. "
                        "Output only the remaining Lua code, no repetition, no explanation."
                    ),
                },
            ]

        combined_stats["continuations"] = continuations
        return full_text, combined_stats

    async def _single_chat(self, messages: list[dict], num_predict: int | None = None) -> tuple[str, dict]:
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
            try:
                detail = response.json().get("error", response.text)
            except Exception:
                detail = response.text
            raise ModelNotReadyError(f"Ollama не смогла загрузить модель '{self._config.model}': {detail}")

        response.raise_for_status()

        data = response.json()
        return data["message"]["content"], _parse_generation_stats(data)

    async def _warmup(self) -> None:
        """Загружает модель в память Ollama минимальным запросом."""
        payload = {
            "model": self._config.model,
            "messages": [{"role": "user", "content": "hi"}],
            "stream": False,
            "options": {"num_predict": 1},
        }
        warmup_timeout = httpx.Timeout(connect=_CONNECT_TIMEOUT, read=600, write=_CONNECT_TIMEOUT, pool=_CONNECT_TIMEOUT)
        response = await self._http.post("/api/chat", json=payload, timeout=warmup_timeout)
        response.raise_for_status()

    def _is_model_present(self, available: list[str]) -> bool:
        model = self._config.model
        model_base = model.split(":")[0]
        return any(m == model or m.startswith(model_base + ":") for m in available)


def _parse_generation_stats(ollama_response: dict) -> dict:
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
        "done_reason":    ollama_response.get("done_reason", "stop"),
    }
