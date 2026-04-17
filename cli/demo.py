#!/usr/bin/env python3
"""
LocalScript · Demo CLI

Интерактивная демонстрация пайплайна генерации Lua-кода:
  ① Анализ задачи → ② RAG-поиск → ③ LLM → ④ Sandbox → ⑤ Review → результат

  pip install httpx rich
  python cli/demo.py                     # интерактивный режим
  python cli/demo.py "напиши функцию sort"  # одиночный запрос
"""
from __future__ import annotations

import asyncio
import itertools
import sys
import time
from dataclasses import dataclass

import httpx
from rich import box
from rich.columns import Columns
from rich.console import Console
from rich.live import Live
from rich.markup import escape
from rich.panel import Panel
from rich.prompt import Prompt
from rich.rule import Rule
from rich.syntax import Syntax
from rich.text import Text
from rich.theme import Theme

# ── Настройки ─────────────────────────────────────────────────────────────────

AGENT_BASE = "http://localhost:8080"
REQUEST_TIMEOUT = 180.0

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

# Стадии пайплайна — сменяются по прошествии N секунд с начала запроса
_STAGES: list[tuple[str, str, float]] = [
    ("📋", "Анализирую задачу",                  0.0),
    ("🔍", "Ищу примеры в базе знаний",           2.0),
    ("✍️ ", "Генерирую Lua-код",                  5.0),
    ("🧪", "Проверяю синтаксис в sandbox",        11.0),
    ("🔎", "Ревьюирую результат",                 17.0),
    ("🔄", "Дорабатываю код  [dim]· попытка 2", 26.0),
    ("🔄", "Дорабатываю код  [dim]· попытка 3", 40.0),
]

_BRAILLE = itertools.cycle("⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏")


# ── Состояние сессии ──────────────────────────────────────────────────────────

@dataclass
class Session:
    session_id:           str | None = None
    original_prompt:      str        = ""
    last_code:            str        = ""
    iteration:            int        = 1
    pending_question:     str        = ""   # вопрос агента, ожидающий ответа

    @property
    def active(self) -> bool:
        return self.session_id is not None

    def short_id(self) -> str:
        return (self.session_id or "")[:8] + "…"


# ── Обращение к API ───────────────────────────────────────────────────────────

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
    r = await client.post(
        f"{AGENT_BASE}/agent_generate",
        json=payload,
        timeout=REQUEST_TIMEOUT,
    )
    r.raise_for_status()
    return r.json()


async def generate(
    client: httpx.AsyncClient,
    *,
    prompt:     str        = "",
    session_id: str | None = None,
    feedback:   str | None = None,
) -> dict:
    """Запускает запрос к агенту и отображает live-прогресс пайплайна."""
    task = asyncio.create_task(
        _post_generate(client, prompt=prompt, session_id=session_id, feedback=feedback)
    )
    t0 = time.monotonic()
    stage_idx = 0

    with Live(console=console, refresh_per_second=10, transient=True) as live:
        while not task.done():
            elapsed = time.monotonic() - t0

            # Переключаем стадию когда пришло время
            while (
                stage_idx + 1 < len(_STAGES)
                and elapsed >= _STAGES[stage_idx + 1][2]
            ):
                stage_idx += 1

            icon, msg, _ = _STAGES[stage_idx]
            ch = next(_BRAILLE)

            line = Text()
            line.append(f"  {ch} ", style="cyan bold")
            line.append(f" {icon}  ")
            line.append(msg, style="stage")
            line.append(f"   {elapsed:.0f}s", style="dim")
            live.update(line)
            await asyncio.sleep(0.08)

    return await task   # пробросит исключение если запрос упал


# ── Вывод результатов ─────────────────────────────────────────────────────────

def _header_rule(text: str, style: str = "cyan") -> None:
    console.print(Rule(text, style=style))


def show_code(code: str, session: Session, elapsed: float) -> None:
    """Выводит сгенерированный Lua-код в панели с подсветкой синтаксиса."""
    console.print()

    # Строка статуса над кодом
    status = Text()
    status.append("  ✓ ", style="ok")
    status.append("Код сгенерирован", style="bold")
    if session.iteration > 1:
        status.append(f"  · итерация {session.iteration}", style="dim")
    status.append(f"  · {elapsed:.1f}s", style="dim")
    console.print(status)

    # Панель с подсветкой — для чтения
    syntax = Syntax(
        code, "lua",
        theme="monokai",
        line_numbers=True,
        word_wrap=False,
        background_color="default",
    )
    console.print(Panel(syntax, border_style="green", padding=(0, 1)))

    # Чистый блок — для копирования (без рамок и номеров строк).
    # Используем print() напрямую: Rich не добавляет никаких символов.
    console.print("  [dim]─── копировать ───────────────[/dim]")
    for line in code.splitlines():
        print(line)
    console.print("  [dim]────────────────────────────────[/dim]")

    # Строка сессии
    if session.active:
        console.print(
            f"  [dim]сессия [cyan]{session.short_id()}[/cyan][/dim]\n"
        )


def show_clarification(question: str) -> None:
    """Выводит уточняющий вопрос агента."""
    console.print()
    console.print(Panel(
        f"[q]{escape(question)}[/q]",
        title="[yellow]❓ Агент уточняет задачу[/yellow]",
        border_style="yellow",
        padding=(0, 2),
        expand=False,
    ))
    console.print()


def show_error(msg: str) -> None:
    console.print(f"\n  [fail]✗[/] {escape(str(msg))}\n")


def show_hint(text: str) -> None:
    console.print(f"  [dim]{text}[/dim]")


# ── Главный цикл ──────────────────────────────────────────────────────────────

async def interactive(client: httpx.AsyncClient) -> None:
    session = Session()

    console.print()
    show_hint("Введите задачу на Lua.  exit — выход")
    console.print()

    while True:
        # ── Ввод ─────────────────────────────────────────────────────────────

        if session.pending_question:
            # Агент ждёт ответа на уточняющий вопрос
            user_input = Prompt.ask("  [q]  ↳ Ответ[/q]").strip()
            if user_input.lower() in ("exit", "quit", "q", ""):
                break
            prompt_for_call = session.original_prompt
            feedback_for_call = user_input
            api_kwargs = dict(
                prompt=prompt_for_call,
                session_id=session.session_id,
                feedback=feedback_for_call,
            )
            session.pending_question = ""

        elif session.last_code:
            # Показываем код — ждём фидбек, new или exit
            show_hint("Введите фидбек  ·  new — новая задача  ·  exit — выход")
            user_input = Prompt.ask("  [mark]❯[/mark]").strip()
            if not user_input or user_input.lower() in ("exit", "quit", "q"):
                break
            if user_input.lower() in ("new", "n", "нью", "новая"):
                session = Session()
                console.print()
                show_hint("Введите задачу на Lua.  exit — выход")
                console.print()
                continue
            api_kwargs = dict(
                prompt=session.original_prompt,
                session_id=session.session_id,
                feedback=user_input,
            )

        else:
            # Первый запрос
            user_input = Prompt.ask("  [mark]❯[/mark]").strip()
            if not user_input or user_input.lower() in ("exit", "quit", "q"):
                break
            session.original_prompt = user_input
            api_kwargs = dict(prompt=user_input)

        # ── Запрос к агенту ───────────────────────────────────────────────────

        t0 = time.monotonic()
        try:
            data = await generate(client, **api_kwargs)
        except httpx.HTTPStatusError as exc:
            show_error(f"HTTP {exc.response.status_code}: {exc.response.text[:200]}")
            continue
        except (httpx.ConnectError, httpx.TimeoutException) as exc:
            show_error(str(exc))
            continue
        elapsed = time.monotonic() - t0

        # ── Разбор ответа ─────────────────────────────────────────────────────

        session.session_id = data.get("session_id") or session.session_id
        session.iteration  = data.get("iteration", 1)
        code          = (data.get("code") or "").strip()
        clarification = (data.get("clarification") or "").strip()

        if clarification:
            session.pending_question = clarification
            show_clarification(clarification)
        elif code:
            session.last_code = code
            show_code(code, session, elapsed)
        else:
            show_error("Агент вернул пустой ответ.")


# ── Одиночный запрос (CLI-аргументы) ─────────────────────────────────────────

async def one_shot(client: httpx.AsyncClient, prompt: str) -> None:
    console.print(f"\n  [dim]Задача: {escape(prompt)}[/dim]\n")
    t0 = time.monotonic()
    try:
        data = await generate(client, prompt=prompt)
    except (httpx.HTTPStatusError, httpx.ConnectError, httpx.TimeoutException) as exc:
        show_error(str(exc))
        sys.exit(1)

    session = Session(
        session_id=data.get("session_id"),
        original_prompt=prompt,
        last_code=(data.get("code") or "").strip(),
        iteration=data.get("iteration", 1),
    )
    clarification = (data.get("clarification") or "").strip()
    if clarification:
        show_clarification(clarification)
        show_hint("Запустите без аргументов для интерактивного режима с ответом на вопрос.")
    elif session.last_code:
        show_code(session.last_code, session, time.monotonic() - t0)


# ── Баннер ────────────────────────────────────────────────────────────────────

_BANNER = """\
[bold cyan]  ╦  ╔═╗╔═╗╔═╗╦  ╔═╗╔═╗╦═╗╦╔═╗╔╦╗[/bold cyan]
[bold cyan]  ║  ║ ║║  ╠═╣║  ╚═╗║  ╠╦╝║╠═╝ ║ [/bold cyan]
[bold cyan]  ╩═╝╚═╝╚═╝╩ ╩╩═╝╚═╝╚═╝╩╚═╩╩   ╩ [/bold cyan]"""


def print_banner() -> None:
    console.print()
    console.print(_BANNER, justify="center")
    console.print(
        "[dim]        LLM Lua Code Generator · MWS Octapi 2025[/dim]",
        justify="center",
    )
    console.print()


# ── Health-check ──────────────────────────────────────────────────────────────

async def health_check(client: httpx.AsyncClient) -> bool:
    try:
        r = await client.get(f"{AGENT_BASE}/health", timeout=3.0)
        if r.status_code == 200:
            console.print(f"  [ok]●[/ok] Агент доступен  [dim]{AGENT_BASE}[/dim]")
            return True
        console.print(f"  [warn]●[/warn] Агент ответил {r.status_code}")
        return True
    except httpx.ConnectError:
        console.print(f"  [fail]●[/fail] Агент недоступен  [dim]{AGENT_BASE}[/dim]")
        console.print("  [warn]Запустите:[/warn] [dim]docker compose up -d[/dim]")
        return False


# ── Точка входа ───────────────────────────────────────────────────────────────

async def main() -> None:
    print_banner()

    async with httpx.AsyncClient() as client:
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
