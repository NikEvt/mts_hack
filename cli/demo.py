#!/usr/bin/env python3
"""
LocalScript · Demo CLI

Интерактивная демонстрация пайплайна генерации Lua-кода:
  ① Анализ задачи → ② RAG-поиск → ③ LLM → ④ Синтаксис → ⑤ Review → результат

  pip install httpx rich
  python cli/demo.py                          # интерактивный режим
  python cli/demo.py "напиши функцию sort"    # одиночный запрос (с clarification-loop)

  Переменные окружения:
    AGENT_URL=http://host:8080  — адрес агента (по умолчанию http://localhost:8080)
"""
from __future__ import annotations

import asyncio
import itertools
import os
import sys
import time
from dataclasses import dataclass

import httpx
from rich.console import Console
from rich.live import Live
from rich.markup import escape
from rich.panel import Panel
from rich.prompt import Prompt
from rich.rule import Rule
from rich.syntax import Syntax
from rich.text import Text
from rich.theme import Theme

AGENT_BASE = os.getenv("AGENT_URL", "http://localhost:8080").rstrip("/")
# Таймаут на чтение ответа (модель может генерировать долго на холодном старте).
# Переопределяется: AGENT_TIMEOUT=600 python cli/demo.py
REQUEST_TIMEOUT = float(os.getenv("AGENT_TIMEOUT", "300"))

_THEME = Theme({
    "ok":    "bold green",
    "fail":  "bold red",
    "warn":  "bold yellow",
    "info":  "bold cyan",
    "dim":   "dim white",
    "stage": "cyan",
    "q":     "bold yellow",
    "mark":  "bold green",
})
console = Console(theme=_THEME, highlight=False)

# Стадии при первом запросе.
# Первая стадия покрывает clarification-check (LLM-вызов) + начало RAG.
# Если агент задаёт уточняющий вопрос — ответ придёт во время первых двух стадий.
_STAGES_GENERATE: list[tuple[str, str, float]] = [
    ("📋", "Анализирую задачу",                    0.0),
    ("🔍", "Ищу примеры в базе знаний",             5.0),
    ("✍️ ", "Генерирую Lua-код",                    8.0),
    ("🧪", "Валидирую синтаксис",                  18.0),
    ("🔎", "Ревьюирую результат",                  24.0),
    ("🔄", "Дорабатываю код  [dim]· попытка 2[/]", 34.0),
    ("🔄", "Дорабатываю код  [dim]· попытка 3[/]", 50.0),
]

# Стадии при повторном запросе (фидбек / ответ на clarification)
_STAGES_FOLLOWUP: list[tuple[str, str, float]] = [
    ("✍️ ", "Генерирую Lua-код",                    0.0),
    ("🧪", "Валидирую синтаксис",                   8.0),
    ("🔎", "Ревьюирую результат",                  13.0),
    ("🔄", "Дорабатываю код  [dim]· попытка 2[/]", 22.0),
    ("🔄", "Дорабатываю код  [dim]· попытка 3[/]", 35.0),
]

_BRAILLE = itertools.cycle("⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏")


@dataclass
class Session:
    session_id:       str | None = None
    original_prompt:  str        = ""
    last_code:        str        = ""
    iteration:        int        = 1
    pending_question: str        = ""   # уточняющий вопрос агента, ожидающий ответа
    is_followup:      bool       = False  # True если это не первый запрос в сессии

    @property
    def active(self) -> bool:
        return self.session_id is not None

    def short_id(self) -> str:
        return (self.session_id or "")[:8] + "…"


async def _post_generate(
    client: httpx.AsyncClient,
    *,
    prompt:     str        = "",
    session_id: str | None = None,
    feedback:   str | None = None,
) -> dict:
    payload: dict = {"prompt": prompt}
    if session_id:
        payload["session_id"] = session_id
    if feedback is not None:
        payload["feedback"] = feedback
    r = await client.post(f"{AGENT_BASE}/generate", json=payload, timeout=REQUEST_TIMEOUT)
    r.raise_for_status()
    return r.json()


async def generate(
    client: httpx.AsyncClient,
    *,
    prompt:     str        = "",
    session_id: str | None = None,
    feedback:   str | None = None,
    is_followup: bool      = False,
) -> dict:
    """Запускает запрос к агенту и отображает live-прогресс пайплайна."""
    task = asyncio.create_task(
        _post_generate(client, prompt=prompt, session_id=session_id, feedback=feedback)
    )
    t0 = time.monotonic()
    stage_idx = 0
    stages = _STAGES_FOLLOWUP if is_followup else _STAGES_GENERATE

    with Live(console=console, refresh_per_second=10, transient=True) as live:
        while not task.done():
            elapsed = time.monotonic() - t0
            while stage_idx + 1 < len(stages) and elapsed >= stages[stage_idx + 1][2]:
                stage_idx += 1

            icon, msg, _ = stages[stage_idx]
            ch = next(_BRAILLE)
            line = Text()
            line.append(f"  {ch} ", style="cyan bold")
            line.append(f" {icon}  ")
            line.append(msg, style="stage")
            line.append(f"   {elapsed:.0f}s", style="dim")
            live.update(line)
            await asyncio.sleep(0.08)

    return await task


def show_code(code: str, session: Session, elapsed: float) -> None:
    console.print()
    status = Text()
    status.append("  ✓ ", style="ok")
    status.append("Код сгенерирован", style="bold")
    if session.iteration > 1:
        status.append(f"  · итерация {session.iteration}", style="dim")
    status.append(f"  · {elapsed:.1f}s", style="dim")
    console.print(status)

    syntax = Syntax(
        code, "lua",
        theme="monokai",
        line_numbers=True,
        word_wrap=False,
        background_color="default",
    )
    console.print(Panel(syntax, border_style="green", padding=(0, 1)))

    if session.active:
        console.print(f"  [dim]сессия [cyan]{session.short_id()}[/cyan][/dim]\n")


def show_clarification(question: str, original_prompt: str = "") -> None:
    console.print()
    if original_prompt:
        console.print(f"  [dim]Задача: {escape(original_prompt[:80])}{'…' if len(original_prompt) > 80 else ''}[/dim]")
    console.print(Panel(
        f"[q]{escape(question)}[/q]",
        title="[yellow]❓ Уточняющий вопрос[/yellow]",
        subtitle="[dim]Ответьте ниже и нажмите Enter[/dim]",
        border_style="yellow",
        padding=(0, 2),
        expand=False,
    ))
    console.print()


def show_error(msg: str) -> None:
    console.print(f"\n  [fail]✗[/] {escape(str(msg))}\n")


def show_hint(text: str) -> None:
    console.print(f"  [dim]{text}[/dim]")


def show_rule(text: str = "") -> None:
    console.print(Rule(text, style="dim"))


async def _do_request(
    client: httpx.AsyncClient,
    **kwargs,
) -> dict | None:
    """Выполняет запрос с обработкой ошибок. Возвращает None при ошибке."""
    t_start = time.monotonic()
    try:
        return await generate(client, **kwargs)
    except httpx.HTTPStatusError as exc:
        show_error(f"HTTP {exc.response.status_code}: {exc.response.text[:200]}")
    except httpx.ConnectError:
        show_error(f"Агент недоступен ({AGENT_BASE}). Проверьте docker compose up -d")
    except httpx.TimeoutException:
        waited = time.monotonic() - t_start
        show_error(
            f"Нет ответа за {waited:.0f}s (лимит {REQUEST_TIMEOUT:.0f}s). "
            f"Модель может быть на холодном старте — проверьте: docker compose logs agent"
        )
    except httpx.NetworkError as exc:
        show_error(f"Соединение разорвано: {exc}")
    except Exception as exc:
        show_error(f"Неожиданная ошибка: {type(exc).__name__}: {exc}")
    return None


def _parse_response(data: dict, session: Session) -> tuple[str, str]:
    """Обновляет сессию из ответа. Возвращает (code, clarification)."""
    session.session_id = data.get("session_id") or session.session_id
    session.iteration  = data.get("iteration", 1)
    code          = (data.get("code") or "").strip()
    clarification = (data.get("clarification") or "").strip()
    return code, clarification


async def interactive(client: httpx.AsyncClient) -> None:
    session = Session()
    console.print()
    show_hint("Введите задачу на Lua.  [dim]exit — выход[/dim]")
    console.print()

    while True:
        if session.pending_question:
            # Агент ждёт ответа — показываем вопрос и просим ответ
            show_clarification(session.pending_question, session.original_prompt)
            user_input = Prompt.ask("  [q]↳ Ответ[/q]", console=console).strip()
            if not user_input or user_input.lower() in ("exit", "quit", "q"):
                break
            session.pending_question = ""
            t0 = time.monotonic()
            data = await _do_request(
                client,
                prompt=session.original_prompt,
                session_id=session.session_id,
                feedback=user_input,
                is_followup=True,
            )
            if data is None:
                continue

        elif session.last_code:
            # Код уже есть — ждём фидбек
            show_hint("Введите фидбек  ·  [dim]new — новая задача  ·  exit — выход[/dim]")
            user_input = Prompt.ask("  [mark]❯[/mark]", console=console).strip()
            if not user_input or user_input.lower() in ("exit", "quit", "q"):
                break
            if user_input.lower() in ("new", "n", "нью", "новая"):
                session = Session()
                console.print()
                show_rule()
                show_hint("Введите задачу на Lua.  [dim]exit — выход[/dim]")
                console.print()
                continue
            t0 = time.monotonic()
            data = await _do_request(
                client,
                prompt=session.original_prompt,
                session_id=session.session_id,
                feedback=user_input,
                is_followup=True,
            )
            if data is None:
                continue

        else:
            # Первый запрос в сессии
            user_input = Prompt.ask("  [mark]❯[/mark]", console=console).strip()
            if not user_input or user_input.lower() in ("exit", "quit", "q"):
                break
            session.original_prompt = user_input
            t0 = time.monotonic()
            data = await _do_request(
                client,
                prompt=user_input,
                is_followup=False,
            )
            if data is None:
                continue

        elapsed = time.monotonic() - t0
        code, clarification = _parse_response(data, session)

        if clarification:
            session.pending_question = clarification
            # pending_question → следующая итерация цикла покажет панель и спросит ответ
        elif code:
            session.last_code = code
            show_code(code, session, elapsed)
        else:
            show_error("Агент вернул пустой ответ.")


async def one_shot(client: httpx.AsyncClient, prompt: str) -> None:
    """Одиночный запрос. При clarification — продолжает диалог интерактивно."""
    console.print(f"\n  [dim]Задача: {escape(prompt)}[/dim]\n")
    session = Session(original_prompt=prompt)

    t0 = time.monotonic()
    data = await _do_request(client, prompt=prompt, is_followup=False)
    if data is None:
        sys.exit(1)

    elapsed = time.monotonic() - t0
    code, clarification = _parse_response(data, session)

    if clarification:
        # Входим в clarification-loop — не бросаем пользователя
        session.pending_question = clarification
        show_clarification(clarification, prompt)

        while session.pending_question:
            user_input = Prompt.ask("  [q]↳ Ответ[/q]", console=console).strip()
            if not user_input or user_input.lower() in ("exit", "quit", "q"):
                return
            session.pending_question = ""
            t0 = time.monotonic()
            data = await _do_request(
                client,
                prompt=session.original_prompt,
                session_id=session.session_id,
                feedback=user_input,
                is_followup=True,
            )
            if data is None:
                return
            elapsed = time.monotonic() - t0
            code, clarification = _parse_response(data, session)
            if clarification:
                session.pending_question = clarification
                show_clarification(clarification, prompt)
            elif code:
                session.last_code = code
                show_code(code, session, elapsed)
                return

    elif code:
        session.last_code = code
        show_code(code, session, elapsed)
    else:
        show_error("Агент вернул пустой ответ.")


_BANNER = """\
[bold cyan]  ╦  ╔═╗╔═╗╔═╗╦  ╔═╗╔═╗╦═╗╦╔═╗╔╦╗[/bold cyan]
[bold cyan]  ║  ║ ║║  ╠═╣║  ╚═╗║  ╠╦╝║╠═╝ ║ [/bold cyan]
[bold cyan]  ╩═╝╚═╝╚═╝╩ ╩╩═╝╚═╝╚═╝╩╚═╩╩   ╩ [/bold cyan]"""


def print_banner() -> None:
    console.print()
    console.print(_BANNER, justify="center")
    console.print("[dim]        LLM Lua Code Generator · MWS Octapi 2025[/dim]", justify="center")
    console.print()


async def health_check(client: httpx.AsyncClient) -> bool:
    try:
        r = await client.get(f"{AGENT_BASE}/health", timeout=3.0)
        ok = r.status_code == 200
        icon = "[ok]●[/ok]" if ok else "[warn]●[/warn]"
        console.print(f"  {icon} Агент [dim]{AGENT_BASE}[/dim]")
        return ok
    except httpx.ConnectError:
        console.print(f"  [fail]●[/fail] Агент недоступен [dim]{AGENT_BASE}[/dim]")
        console.print("  [warn]Запустите:[/warn] [dim]docker compose up -d[/dim]")
        console.print("  [dim]Другой адрес: AGENT_URL=http://host:8080 python cli/demo.py[/dim]")
        return False


async def main() -> None:
    print_banner()
    # connect=10s (агент не отвечает на коннект → быстрая ошибка)
    # read=REQUEST_TIMEOUT (модель генерирует долго → ждём)
    _timeout = httpx.Timeout(connect=10.0, read=REQUEST_TIMEOUT, write=10.0, pool=10.0)
    async with httpx.AsyncClient(timeout=_timeout) as client:
        if not await health_check(client):
            sys.exit(1)

        if len(sys.argv) > 1:
            await one_shot(client, " ".join(sys.argv[1:]))
        else:
            try:
                await interactive(client)
            except EOFError:
                pass

    console.print("\n  [dim]До свидания.[/dim]\n")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        console.print("\n  [dim]Прервано.[/dim]\n")
