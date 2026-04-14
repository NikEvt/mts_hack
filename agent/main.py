"""
FastAPI-приложение LocalScript Agent.

Точка входа сервиса. Отвечает за:
  - HTTP-эндпоинт POST /generate (контракт с жюри)
  - HTTP-эндпоинт GET /health (для docker-compose healthcheck)
  - Жизненный цикл ресурсов: создание и закрытие HTTP-клиентов

Агентность (сессионный цикл):
  Эндпоинт /generate поддерживает три режима работы:
    1. Первый вызов (без session_id): создаёт сессию, при неоднозначном промпте
       возвращает уточняющий вопрос в поле clarification (code = "").
    2. Ответ на уточнение (session_id + feedback, last_code == ""):
       сохраняет ответ пользователя, запускает генерацию с контекстом.
    3. Фидбек на код (session_id + feedback, last_code != ""):
       добавляет замечания в историю, перегенерирует с учётом правок.
    4. Повторный запрос без feedback: возвращает последний результат.

  Поля session_id и feedback в запросе опциональны — API backward-compatible.
"""

import asyncio
import logging
import os
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from agent_loop import AgentLoop, SessionContext
from clarification_agent import ClarificationAgent
from config import AgentConfig, load_config
from llm_client import ModelNotReadyError, OllamaClient
from review_agent import ReviewAgent
from session_store import SessionData, SessionStore


logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s  %(levelname)-8s  %(name)s — %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger(__name__)


# ── Pydantic-схемы (контракт API по OpenAPI-спеке) ───────────────────────────


class GenerateRequest(BaseModel):
    prompt: str = Field(..., description="Задача на естественном языке (ru/en)")
    session_id: str | None = Field(None, description="ID сессии для продолжения диалога")
    feedback: str | None = Field(None, description="Отзыв пользователя на предыдущий результат")


class GenerateResponse(BaseModel):
    code: str = Field(..., description="Сгенерированный Lua-код")
    session_id: str | None = Field(None, description="ID сессии для продолжения")
    clarification: str | None = Field(None, description="Уточняющий вопрос к пользователю")
    iteration: int = Field(1, description="Номер итерации генерации")


# ── Жизненный цикл приложения ─────────────────────────────────────────────────


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Инициализация при старте и очистка при shutdown."""
    config: AgentConfig = load_config()
    logger.info("Конфиг загружен. Модель: %s | Ollama: %s", config.model, config.ollama_host)

    llm = OllamaClient(config)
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

    # Сессионный слой и агент уточнений (только если агентность включена)
    eviction_task = None
    if config.agentic_enabled:
        session_store = SessionStore(ttl_seconds=config.session_ttl_seconds)
        clarification_agent = ClarificationAgent(llm=llm, config=config)
        eviction_task = asyncio.create_task(
            _run_eviction_loop(session_store, interval=60),
            name="session-eviction",
        )
        logger.info("Агентность включена: сессии и уточняющие вопросы активны.")
    else:
        session_store = None
        clarification_agent = None
        logger.info("Агентность отключена (agentic_enabled=false). Stateless-режим.")

    try:
        await llm.ensure_model_ready()
        logger.info("Модель готова к работе.")
    except ModelNotReadyError as exc:
        logger.warning("Модель не готова при старте: %s", exc)

    app.state.agent = agent
    app.state.llm = llm
    app.state.sandbox_http = sandbox_http
    app.state.retriever = retriever
    app.state.session_store = session_store
    app.state.clarification_agent = clarification_agent

    yield

    logger.info("Завершение работы. Закрываем HTTP-клиенты.")
    if eviction_task is not None:
        eviction_task.cancel()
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

    Поддерживает многоитерационный диалог через опциональные поля
    session_id и feedback. Без этих полей работает как прежде — stateless.
    """
    logger.info(
        "POST /generate | session=%s | feedback=%s | prompt: %.80s…",
        request.session_id,
        bool(request.feedback),
        request.prompt or "(no prompt)",
    )

    agent: AgentLoop = app.state.agent

    # ── Stateless-режим (agentic_enabled=false) ───────────────────────────────
    if app.state.session_store is None:
        try:
            code = await agent.generate(request.prompt)
        except ModelNotReadyError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except Exception as exc:
            logger.exception("Необработанная ошибка при генерации кода")
            raise HTTPException(status_code=500, detail="Внутренняя ошибка агента") from exc
        logger.info("Генерация завершена (stateless). Размер кода: %d символов.", len(code))
        return GenerateResponse(code=code)

    store: SessionStore = app.state.session_store
    clarification_agent: ClarificationAgent = app.state.clarification_agent

    # ── Продолжение существующей сессии ───────────────────────────────────────
    if request.session_id is not None:
        session = await store.get(request.session_id)

        if session is None:
            if not request.prompt:
                raise HTTPException(
                    status_code=400,
                    detail="Session not found or expired. Provide prompt to start a new session.",
                )
            logger.warning(
                "Session %s not found/expired. Treating as first call.",
                request.session_id,
            )
            return await _handle_first_call(request, store, clarification_agent, agent)

        # Ветка А: last_code == "" → сессия создана, но кода ещё нет.
        # feedback содержит ответ пользователя на уточняющий вопрос.
        if session.last_code == "" and request.feedback is not None:
            logger.info("Session %s: clarification answer received.", request.session_id)
            await store.add_clarification(
                request.session_id,
                question=session.clarifications[-1][0] if session.clarifications else "",
                answer=request.feedback,
            )
            session = await store.get(request.session_id)
            return await _handle_generate(session, store, agent)

        # Ветка Б: last_code != "" и есть фидбек → перегенерация с правками
        if request.feedback is not None:
            logger.info("Session %s: feedback received (iteration %d).", request.session_id, session.iteration)
            await store.add_feedback(request.session_id, request.feedback)
            session = await store.get(request.session_id)
            return await _handle_generate(session, store, agent)

        # Ветка В: session_id без feedback → вернуть последний результат
        logger.info("Session %s: returning cached result.", request.session_id)
        return GenerateResponse(
            code=session.last_code,
            session_id=session.session_id,
            iteration=session.iteration,
        )

    # ── Первый вызов (нет session_id) ─────────────────────────────────────────
    return await _handle_first_call(request, store, clarification_agent, agent)


@app.get("/health")
async def health() -> dict:
    """Healthcheck для docker-compose и мониторинга."""
    return {"status": "ok"}


# ── Вспомогательные функции ───────────────────────────────────────────────────


async def _handle_first_call(
    request: GenerateRequest,
    store: SessionStore,
    clarification_agent: ClarificationAgent,
    agent: AgentLoop,
) -> GenerateResponse:
    """Создаёт сессию, при неоднозначном промпте задаёт уточнение, иначе генерирует."""
    session = await store.create(original_prompt=request.prompt)

    clarification_result = await clarification_agent.check(request.prompt)

    if clarification_result.needs_clarification:
        # Сохраняем вопрос с пустым ответом (placeholder) — будет заполнен при следующем вызове
        await store.add_clarification(
            session.session_id,
            question=clarification_result.question,
            answer="",
        )
        logger.info(
            "Session %s: clarification requested — %s",
            session.session_id,
            clarification_result.question,
        )
        return GenerateResponse(
            code="",  # контракт требует поле code; пустая строка валидна
            session_id=session.session_id,
            clarification=clarification_result.question,
            iteration=1,
        )

    # Промпт однозначен → генерируем сразу
    return await _handle_generate(session, store, agent)


async def _handle_generate(
    session: SessionData,
    store: SessionStore,
    agent: AgentLoop,
) -> GenerateResponse:
    """Запускает AgentLoop с сессионным контекстом и сохраняет результат."""
    ctx = SessionContext(
        original_prompt=session.original_prompt,
        clarifications=[(q, a) for q, a in session.clarifications if a],
        feedback_history=list(session.feedback_history),
        iteration=session.iteration,
    )

    try:
        code = await agent.generate(
            user_prompt=session.original_prompt,
            session_context=ctx,
        )
    except ModelNotReadyError as exc:
        logger.error("Модель недоступна: %s", exc)
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Необработанная ошибка при генерации кода")
        raise HTTPException(status_code=500, detail="Внутренняя ошибка агента") from exc

    current_iteration = session.iteration
    await store.update(session.session_id, last_code=code, iteration=current_iteration + 1)

    logger.info(
        "Session %s: code generated (iteration %d, %d chars).",
        session.session_id, current_iteration, len(code),
    )
    return GenerateResponse(
        code=code,
        session_id=session.session_id,
        iteration=current_iteration,
    )


async def _run_eviction_loop(store: SessionStore, interval: int = 60) -> None:
    """Background task: периодически удаляет протухшие сессии."""
    try:
        while True:
            await asyncio.sleep(interval)
            store.evict_expired()
    except asyncio.CancelledError:
        pass
