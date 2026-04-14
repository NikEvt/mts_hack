"""
FastAPI-приложение LocalScript Agent.

Точка входа сервиса. Отвечает за:
  - HTTP-эндпоинт POST /generate (контракт с жюри)
  - HTTP-эндпоинт GET /health (для docker-compose healthcheck)
  - Жизненный цикл ресурсов: создание и закрытие HTTP-клиентов
"""

import logging
import os
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from agent_loop import AgentLoop
from config import AgentConfig, load_config
from llm_client import ModelNotReadyError, OllamaClient
from review_agent import ReviewAgent


logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s  %(levelname)-8s  %(name)s — %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger(__name__)


# ── Pydantic-схемы (контракт API по OpenAPI-спеке) ───────────────────────────


class GenerateRequest(BaseModel):
    prompt: str = Field(..., description="Задача на естественном языке (ru/en)")


class GenerateResponse(BaseModel):
    code: str = Field(..., description="Сгенерированный Lua-код")


# ── Жизненный цикл приложения ─────────────────────────────────────────────────


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Инициализация при старте и очистка при shutdown.

    FastAPI гарантирует вызов cleanup-части даже при падении сервиса.
    """
    config: AgentConfig = load_config()
    logger.info("Конфиг загружен. Модель: %s | Ollama: %s", config.model, config.ollama_host)

    llm = OllamaClient(config)
    # Один долгоживущий AsyncClient для запросов в Lua-sandbox
    sandbox_http = httpx.AsyncClient()

    # Инициализируем RAG-ретривер если включён
    retriever = None
    if config.rag_enabled:
        try:
            from rag.embedder import Embedder
            from rag.retriever import HybridRetriever
            embedder = Embedder(model_name=config.embedding_model, device=config.embedding_device)
            retriever = HybridRetriever(
                qdrant_url=config.qdrant_url,
                collection_name=config.qdrant_collection,
                embedder=embedder,
                top_k=config.rag_top_k,
                score_threshold=config.rag_score_threshold,
            )
            logger.info("RAG включён. Qdrant: %s | Коллекция: %s", config.qdrant_url, config.qdrant_collection)
        except Exception as exc:
            logger.warning("RAG инициализация не удалась (%s). Работаем без RAG.", exc)
            retriever = None

    reviewer = ReviewAgent(llm=llm, config=config)
    agent = AgentLoop(llm=llm, config=config, http=sandbox_http, retriever=retriever, reviewer=reviewer)

    # Проверяем готовность модели при старте, чтобы поймать проблему рано.
    # Не падаем — сервис должен ответить на /health даже если Ollama ещё греется.
    try:
        await llm.ensure_model_ready()
        logger.info("Модель готова к работе.")
    except ModelNotReadyError as exc:
        logger.warning("Модель не готова при старте: %s", exc)

    # Сохраняем зависимости в app.state — FastAPI-конвенция для разделения
    # между lifespan и обработчиками запросов без глобальных переменных.
    app.state.agent = agent
    app.state.llm = llm
    app.state.sandbox_http = sandbox_http
    app.state.retriever = retriever

    yield  # приложение работает

    # Cleanup
    logger.info("Завершение работы. Закрываем HTTP-клиенты.")
    await llm.close()
    await sandbox_http.aclose()
    if retriever is not None:
        await retriever.close()


app = FastAPI(
    title="LocalScript Agent",
    description="LLM-агент для генерации Lua-кода на LowCode-платформе",
    version="1.0.0",
    lifespan=lifespan,
)


# ── Эндпоинты ─────────────────────────────────────────────────────────────────


@app.post("/generate", response_model=GenerateResponse)
async def generate(request: GenerateRequest) -> GenerateResponse:
    """Генерирует Lua-код по описанию задачи на естественном языке.

    Внутри выполняется полный агентский цикл:
    генерация → валидация в sandbox → исправление (до 3 попыток).
    """
    logger.info("POST /generate | prompt: %.80s…", request.prompt)

    try:
        code = await app.state.agent.generate(request.prompt)
    except ModelNotReadyError as exc:
        # Модель не загружена — проблема инфраструктуры, не баг агента.
        # 503 Service Unavailable точнее описывает ситуацию, чем 500.
        logger.error("Модель недоступна: %s", exc)
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Необработанная ошибка при генерации кода")
        raise HTTPException(status_code=500, detail="Внутренняя ошибка агента") from exc

    logger.info("Генерация завершена. Размер кода: %d символов.", len(code))
    return GenerateResponse(code=code)


@app.get("/health")
async def health() -> dict:
    """Healthcheck для docker-compose и мониторинга."""
    return {"status": "ok"}
