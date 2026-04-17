"""
FastAPI-приложение LocalScript Agent.

Эндпоинты:
  POST /generate       — stateless генерация Lua-кода (без clarification).
  POST /agent_generate — агентный режим: clarification + сессионный диалог.
  GET  /health         — healthcheck для docker-compose.
"""

import asyncio
import logging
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


class GenerateRequest(BaseModel):
    prompt: str = Field(..., description="Текст задачи на естественном языке")


class GenerateResponse(BaseModel):
    code: str = Field(..., description="Сгенерированный Lua-код")


class AgentRequest(BaseModel):
    prompt: str = Field(..., description="Задача на естественном языке (ru/en)")
    session_id: str | None = Field(None, description="ID сессии для продолжения диалога")
    feedback: str | None = Field(None, description="Отзыв пользователя на предыдущий результат")


class AgentResponse(BaseModel):
    code: str = Field(..., description="Сгенерированный Lua-код")
    session_id: str | None = Field(None, description="ID сессии для продолжения")
    clarification: str | None = Field(None, description="Уточняющий вопрос к пользователю")
    iteration: int = Field(1, description="Номер итерации генерации")


@asynccontextmanager
async def lifespan(app: FastAPI):
    config: AgentConfig = load_config()

    logging.basicConfig(
        level=config.log_level.upper(),
        format="%(asctime)s  %(levelname)-8s  %(name)s — %(message)s",
        datefmt="%H:%M:%S",
    )
    logger = logging.getLogger(__name__)
    logger.info("Конфиг загружен. Модель: %s | Ollama: %s", config.model, config.ollama_host)

    llm = OllamaClient(config)
    sandbox_http = httpx.AsyncClient()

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
                token_budget=config.rag_token_budget,
            )
            logger.info("RAG включён. Qdrant: %s | Коллекция: %s", config.qdrant_url, config.qdrant_collection)
        except Exception as exc:
            logger.warning("RAG инициализация не удалась (%s). Работаем без RAG.", exc)

    reviewer = ReviewAgent(llm=llm, config=config)
    agent = AgentLoop(llm=llm, config=config, http=sandbox_http, retriever=retriever, reviewer=reviewer)

    session_store = SessionStore(ttl_seconds=config.session_ttl_seconds)
    clarification_agent = ClarificationAgent(llm=llm, config=config)
    eviction_task = asyncio.create_task(
        _run_eviction_loop(session_store),
        name="session-eviction",
    )
    logger.info("Агентный режим активен. Stateless /generate и агентный /agent_generate готовы.")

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

    logger.info("Завершение работы.")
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

logger = logging.getLogger(__name__)


@app.post("/generate", response_model=GenerateResponse)
async def generate(request: GenerateRequest) -> GenerateResponse:
    """Stateless генерация: clarification не запускается, сессии не используются."""
    logger.info("POST /generate | prompt: %.80s…", request.prompt or "(no prompt)")

    agent: AgentLoop = app.state.agent
    try:
        code = await agent.generate(request.prompt)
    except ModelNotReadyError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Необработанная ошибка при генерации кода")
        raise HTTPException(status_code=500, detail="Внутренняя ошибка агента") from exc

    logger.info("Генерация завершена (stateless). Размер кода: %d символов.", len(code))
    return GenerateResponse(code=code)


@app.post("/agent_generate", response_model=AgentResponse)
async def agent_generate(request: AgentRequest) -> AgentResponse:
    """Агентный режим: clarification + сессионный диалог с feedback."""
    logger.info(
        "POST /agent_generate | session=%s | feedback=%s | prompt: %.80s…",
        request.session_id,
        bool(request.feedback),
        request.prompt or "(no prompt)",
    )

    agent: AgentLoop = app.state.agent
    store: SessionStore = app.state.session_store
    clarification_agent: ClarificationAgent = app.state.clarification_agent

    if request.session_id is not None:
        session = await store.get(request.session_id)

        if session is None:
            if not request.prompt:
                raise HTTPException(
                    status_code=400,
                    detail="Session not found or expired. Provide prompt to start a new session.",
                )
            logger.warning("Session %s not found/expired. Treating as first call.", request.session_id)
            return await _handle_first_call(request, store, clarification_agent, agent)

        if session.last_code == "" and request.feedback is not None:
            logger.info("Session %s: clarification answer received.", request.session_id)
            await store.add_clarification(
                request.session_id,
                question=session.clarifications[-1][0] if session.clarifications else "",
                answer=request.feedback,
            )
            session = await store.get(request.session_id)
            return await _handle_generate(session, store, agent)

        if request.feedback is not None:
            logger.info("Session %s: feedback received (iteration %d).", request.session_id, session.iteration)
            await store.add_feedback(request.session_id, request.feedback)
            session = await store.get(request.session_id)
            return await _handle_generate(session, store, agent)

        logger.info("Session %s: returning cached result.", request.session_id)
        return AgentResponse(
            code=session.last_code,
            session_id=session.session_id,
            iteration=session.iteration,
        )

    return await _handle_first_call(request, store, clarification_agent, agent)


@app.get("/health")
async def health() -> dict:
    return {"status": "ok"}


async def _handle_first_call(
    request: AgentRequest,
    store: SessionStore,
    clarification_agent: ClarificationAgent,
    agent: AgentLoop,
) -> AgentResponse:
    session = await store.create(original_prompt=request.prompt)
    clarification_result = await clarification_agent.check(request.prompt)

    if clarification_result.needs_clarification:
        await store.add_clarification(
            session.session_id,
            question=clarification_result.question,
            answer="",
        )
        logger.info("Session %s: clarification requested — %s", session.session_id, clarification_result.question)
        return AgentResponse(
            code="",
            session_id=session.session_id,
            clarification=clarification_result.question,
            iteration=1,
        )

    return await _handle_generate(session, store, agent)


async def _handle_generate(
    session: SessionData,
    store: SessionStore,
    agent: AgentLoop,
) -> AgentResponse:
    ctx = SessionContext(
        original_prompt=session.original_prompt,
        clarifications=[(q, a) for q, a in session.clarifications if a],
        feedback_history=list(session.feedback_history),
        iteration=session.iteration,
    )

    try:
        code = await agent.generate(user_prompt=session.original_prompt, session_context=ctx)
    except ModelNotReadyError as exc:
        logger.error("Модель недоступна: %s", exc)
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Необработанная ошибка при генерации кода")
        raise HTTPException(status_code=500, detail="Внутренняя ошибка агента") from exc

    current_iteration = session.iteration
    await store.update(session.session_id, last_code=code, iteration=current_iteration + 1)
    logger.info("Session %s: code generated (iteration %d, %d chars).", session.session_id, current_iteration, len(code))
    return AgentResponse(code=code, session_id=session.session_id, iteration=current_iteration)


async def _run_eviction_loop(store: SessionStore, interval: int = 60) -> None:
    try:
        while True:
            await asyncio.sleep(interval)
            store.evict_expired()
    except asyncio.CancelledError:
        pass
