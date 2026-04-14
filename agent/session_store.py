"""
SessionStore — in-memory хранилище сессий с TTL.

Сессия связывает несколько HTTP-запросов к /generate в единый диалог:
  1. Первый вызов → создаём сессию, возможно задаём уточняющий вопрос.
  2. Ответ на уточнение / фидбек → обновляем сессию, перегенерируем.

Eviction: периодическая — через background task (не на каждый запрос).
Хранилище живёт в памяти процесса; персистентность не нужна для хакатона.
"""

from __future__ import annotations

import asyncio
import logging
import time
import uuid
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)


@dataclass
class SessionData:
    """Снимок состояния одной сессии."""

    session_id: str
    original_prompt: str
    clarifications: list[tuple[str, str]]  # [(question, answer), ...]
    feedback_history: list[str]
    last_code: str        # "" = код ещё не генерировался
    iteration: int        # номер последней завершённой итерации генерации
    created_at: float
    last_accessed: float


class SessionStore:
    """In-memory хранилище сессий с TTL-eviction.

    Args:
        ttl_seconds:  время жизни сессии без обращений (по умолчанию 15 мин).
        max_sessions: максимальное число активных сессий (0 = без ограничений).
    """

    def __init__(self, ttl_seconds: int = 900, max_sessions: int = 0) -> None:
        self._ttl = ttl_seconds
        self._max = max_sessions
        self._store: dict[str, SessionData] = {}
        self._lock = asyncio.Lock()

    # ── Public API ────────────────────────────────────────────────────────────

    async def create(self, original_prompt: str) -> SessionData:
        """Создать новую сессию и вернуть её данные."""
        async with self._lock:
            if self._max and len(self._store) >= self._max:
                # Принудительно вычищаем перед созданием
                self._evict_locked()
                if len(self._store) >= self._max:
                    raise RuntimeError(f"Session limit reached ({self._max})")
            session_id = str(uuid.uuid4())
            now = time.monotonic()
            session = SessionData(
                session_id=session_id,
                original_prompt=original_prompt,
                clarifications=[],
                feedback_history=[],
                last_code="",
                iteration=1,
                created_at=now,
                last_accessed=now,
            )
            self._store[session_id] = session
            logger.debug("Session created: %s", session_id)
            return session

    async def get(self, session_id: str) -> SessionData | None:
        """Получить сессию по ID. Возвращает None если не найдена или истекла."""
        async with self._lock:
            session = self._store.get(session_id)
            if session is None:
                return None
            if time.monotonic() - session.last_accessed > self._ttl:
                del self._store[session_id]
                logger.debug("Session evicted on access (TTL): %s", session_id)
                return None
            session.last_accessed = time.monotonic()
            return session

    async def update(self, session_id: str, **kwargs) -> None:
        """Обновить поля сессии.

        Поддерживаемые kwargs: last_code, iteration.
        Для clarifications и feedback_history используй add_clarification() и add_feedback().
        """
        async with self._lock:
            session = self._store.get(session_id)
            if session is None:
                raise KeyError(f"Session {session_id!r} not found")
            for key, value in kwargs.items():
                if not hasattr(session, key):
                    raise AttributeError(f"SessionData has no field {key!r}")
                object.__setattr__(session, key, value)
            session.last_accessed = time.monotonic()

    async def add_clarification(self, session_id: str, question: str, answer: str) -> None:
        """Добавить пару (вопрос, ответ) к сессии."""
        async with self._lock:
            session = self._store.get(session_id)
            if session is None:
                raise KeyError(f"Session {session_id!r} not found")

            if session.clarifications and session.clarifications[-1][1] == "":
                pending_q = session.clarifications[-1][0]
                session.clarifications[-1] = (pending_q, answer)
            else:
                session.clarifications.append((question, answer))

            session.last_accessed = time.monotonic()

    async def add_feedback(self, session_id: str, feedback: str) -> None:
        """Добавить текст фидбека в историю сессии."""
        async with self._lock:
            session = self._store.get(session_id)
            if session is None:
                raise KeyError(f"Session {session_id!r} not found")
            session.feedback_history.append(feedback)
            session.last_accessed = time.monotonic()

    def evict_expired(self) -> None:
        """Удалить сессии, к которым не обращались дольше TTL.

        Вызывается из background task, не требует блокировки
        (вызывается из asyncio event loop, без конкурентного доступа).
        """
        self._evict_locked()

    # ── Internal ──────────────────────────────────────────────────────────────

    def _evict_locked(self) -> None:
        """Eviction без захвата лока — вызывать только внутри async with self._lock."""
        now = time.monotonic()
        expired = [
            sid for sid, s in self._store.items()
            if now - s.last_accessed > self._ttl
        ]
        for sid in expired:
            del self._store[sid]
            logger.debug("Session evicted (TTL): %s", sid)
