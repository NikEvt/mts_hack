#!/usr/bin/env python3
"""
LocalScript — удобный поток событий.

Фаза 1: Ждёт, пока сервисы станут healthy, и выводит уведомления.
Фаза 2: Стримит только ключевые события пайплайна генерации.

Использование:
    python watch.py                              # docker-compose.yml
    python watch.py -f docker-compose.cpu.yml
    python watch.py -f docker-compose.bundled.yml --services ollama,agent
"""

import argparse
import json
import re
import subprocess
import sys
import time

# ── ANSI ──────────────────────────────────────────────────────────────────────

C = {
    "rst":  "\033[0m",
    "dim":  "\033[2m",
    "bold": "\033[1m",
    "grn":  "\033[32m",
    "ylw":  "\033[33m",
    "blu":  "\033[34m",
    "cyn":  "\033[36m",
    "red":  "\033[31m",
}


def col(name: str, text: str) -> str:
    return f"{C[name]}{text}{C['rst']}"


# ── Паттерны событий ──────────────────────────────────────────────────────────
#
# Каждая запись: (regex, иконка, цвет, функция форматирования текста)
# Функция получает match-объект и возвращает строку события.

EVENTS = [
    # Старт агента
    (r"Конфиг загружен.*Модель: (\S+)",
     "⚙️ ", "blu",  lambda m: f"Конфиг загружен. Модель: {m[1]}"),
    (r"Модель готова к работе",
     "🤖", "grn",  lambda _: "Модель загружена и готова"),
    (r"Модель не готова при старте: (.*)",
     "⚠️ ", "ylw",  lambda m: f"Модель не готова: {m[1][:70]}"),
    (r"RAG включён.*Qdrant: (\S+)",
     "🗂 ", "blu",  lambda m: f"RAG включён, Qdrant: {m[1]}"),

    # Входящий запрос
    (r"POST /generate \| prompt: (.{1,70})",
     "📥", "cyn",  lambda m: f"Запрос: {m[1].rstrip('…').strip()}"),

    # Шаги пайплайна
    (r"RAG: retrieved (\d+) chunks",
     "📚", "dim",  lambda m: f"RAG: найдено {m[1]} чанков"),
    (r"RAG: no chunks above threshold",
     "📚", "dim",  lambda _: "RAG: нет чанков выше порога, используем static prompt"),
    (r"Попытка генерации (\d+)/(\d+)",
     "🔄", "blu",  lambda m: f"Генерация — попытка {m[1]} из {m[2]}"),
    (r"Метрики генерации: (.+)",
     "📊", "dim",  lambda m: f"Метрики: {m[1]}"),

    # Код
    (r"Код сгенерирован \(попытка (\d+), (\d+) симв\.\): (.*)",
     "📄", "dim",  lambda m: f"попытка {m[1]}: {m[3][:120]}"),

    # Sandbox
    (r"Sandbox: ошибка \(попытка (\d+)\): line=(\S+) — (.*)",
     "⚠️ ", "ylw",  lambda m: f"Sandbox FAIL (попытка {m[1]}), строка {m[2]}: {m[3][:80]}"),
    (r"Sandbox недоступен",
     "⚠️ ", "ylw",  lambda _: "Sandbox недоступен — пропускаем валидацию"),

    # Review
    (r"Код одобрен ревьюером на попытке (\d+)",
     "✅", "grn",  lambda m: f"Ревью: APPROVED (попытка {m[1]})"),
    (r"Ревью отклонено \(попытка (\d+)\): (.*)",
     "🔁", "ylw",  lambda m: f"Ревью: REJECTED (попытка {m[1]})"),
    (r"ReviewAgent: REJECTED — (.*)",
     "   ", "ylw",  lambda m: f"  ↳ {m[1]}"),
    (r"ReviewAgent не подключён",
     "⏭ ", "dim",  lambda _: "ReviewAgent отключён — пропускаем"),
    (r"ReviewAgent.*ошибка.*Пропускаем",
     "⚠️ ", "ylw",  lambda _: "ReviewAgent недоступен — пропускаем"),

    # Итог
    (r"Генерация завершена.*?(\d+ символов)",
     "✨", "grn",  lambda m: f"Готово: {m[1]}"),
    (r"Исчерпаны все (\d+) попытки",
     "❌", "red",  lambda m: f"Все {m[1]} попытки исчерпаны — возвращаем последний вариант"),

    # Ошибки
    (r"ERROR\s+\S+ — (.*)",
     "🔴", "red",  lambda m: f"Ошибка: {m[1][:100]}"),
    (r"WARNING\s+\S+ — (.*)",
     "⚠️ ", "ylw",  lambda m: f"Предупреждение: {m[1][:100]}"),
]

COMPILED = [
    (re.compile(pat), icon, c, fn)
    for pat, icon, c, fn in EVENTS
]

# Строки, которые всегда пропускаем (шум)
SKIP = re.compile(r"httpx|HTTP Request|HTTP/1\.")

# Разделитель между запросами
REQUEST_SEP = re.compile(r"POST /generate")


# ── Фаза 1: ожидание сервисов ─────────────────────────────────────────────────

def get_service_states(compose_args: list[str]) -> dict[str, str]:
    """Возвращает {service: health/state} через docker compose ps --format json."""
    try:
        out = subprocess.check_output(
            ["docker", "compose"] + compose_args + ["ps", "--format", "json"],
            stderr=subprocess.DEVNULL, text=True,
            encoding="utf-8",
        )
        result: dict[str, str] = {}
        for line in out.strip().splitlines():
            try:
                s = json.loads(line)
                result[s["Service"]] = s.get("Health") or s.get("State") or ""
            except Exception:
                pass
        return result
    except Exception:
        return {}


def wait_for_services(compose_args: list[str], required: list[str]) -> None:
    ready: set[str] = set()
    print(col("ylw", "⏳  Запускаем сервисы..."))

    while True:
        states = get_service_states(compose_args)
        for svc in required:
            if svc not in ready and states.get(svc) in ("healthy", "running"):
                ready.add(svc)
                print(f"     {col('grn', '✓')}  {col('bold', svc)}")
        if ready >= set(required):
            break
        time.sleep(2)

    print()
    print(f"  {col('bold', col('grn', '🚀  Все сервисы запущены!'))}  Слушаем генерацию...\n")
    print(col("dim", "─" * 56))


# ── Фаза 2: стриминг логов ────────────────────────────────────────────────────

# Префикс вида "agent-1  | " в docker compose logs
_PREFIX = re.compile(r"^\S+\s+\|\s+")
# Timestamp из формата логгера: HH:MM:SS
_TS = re.compile(r"\b(\d{2}:\d{2}:\d{2})\b")


def stream_logs(compose_args: list[str]) -> None:
    cmd = ["docker", "compose"] + compose_args + ["logs", "-f", "--tail", "0", "agent"]
    proc = subprocess.Popen(
        cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, bufsize=1,
        encoding="utf-8",
    )
    try:
        for raw in proc.stdout:  # type: ignore[union-attr]
            line = _PREFIX.sub("", raw.rstrip())
            if not line or SKIP.search(line):
                continue

            for pat, icon, c_name, fn in COMPILED:
                m = pat.search(line)
                if m:
                    ts_m = _TS.search(line)
                    ts = col("dim", ts_m.group(1) if ts_m else "--:--:--")
                    # печатаем разделитель перед каждым новым запросом
                    if REQUEST_SEP.search(line):
                        print(f"\n{col('dim', '─' * 56)}")
                    print(f"  {ts}  {icon}  {col(c_name, fn(m))}")
                    break

    except KeyboardInterrupt:
        pass
    finally:
        proc.terminate()


# ── main ──────────────────────────────────────────────────────────────────────

def main() -> None:
    parser = argparse.ArgumentParser(
        description="LocalScript — красивый поток событий",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "-f", "--file", default="docker-compose.yml",
        help="docker-compose файл (по умолчанию: docker-compose.yml)",
    )
    parser.add_argument(
        "--services", default="ollama,agent,lua-sandbox",
        help="Сервисы для ожидания через запятую (по умолчанию: ollama,agent,lua-sandbox)",
    )
    parser.add_argument(
        "--no-wait", action="store_true",
        help="Пропустить фазу ожидания сервисов, сразу стримить логи",
    )
    args = parser.parse_args()

    compose_args = ["-f", args.file]
    required = [s.strip() for s in args.services.split(",") if s.strip()]

    print(f"\n  {col('bold', col('blu', 'LocalScript  ·  monitor'))}")
    print(col("dim", f"  compose: {args.file}  |  ctrl+c для выхода\n"))

    if not args.no_wait:
        wait_for_services(compose_args, required)

    stream_logs(compose_args)


if __name__ == "__main__":
    main()
