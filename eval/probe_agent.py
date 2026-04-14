#!/usr/bin/env python3
"""
Прогон примерных промптов через REST API агента с записью результатов в лог.

Использование:
    python eval/probe_agent.py
    python eval/probe_agent.py --url http://localhost:8080/generate
    python eval/probe_agent.py --log eval/my_probe.jsonl
    python eval/probe_agent.py --samples tests/example_prompts.json
    python eval/probe_agent.py --dry-run          # показать промпты без вызова API
    python eval/probe_agent.py --delay 2.0        # пауза между запросами (сек)

Формат лога (JSONL, одна запись на строку):
    {
      "timestamp":  "2026-04-14T12:34:56",
      "id":         1,
      "title":      "...",
      "prompt":     "...",     // текст промпта с контекстом, отправленный агенту
      "code":       "...",     // сгенерированный Lua-код (пусто при ошибке)
      "elapsed_s":  1.234,     // wall-time запроса в секундах
      "status":     "ok" | "error" | "http_error" | "timeout",
      "http_code":  200,       // HTTP-код ответа (null при сетевой ошибке)
      "error":      "..."      // описание ошибки (только при status != "ok")
    }
"""

import argparse
import json
import sys
import time
from datetime import datetime
from pathlib import Path

import requests

# ── Дефолтные значения ────────────────────────────────────────────────────────

DEFAULT_URL     = "http://localhost:8080/generate"
DEFAULT_SAMPLES = Path(__file__).parent.parent / "tests" / "example_prompts.json"
DEFAULT_LOG     = Path(__file__).parent / "probe_log.jsonl"
DEFAULT_TIMEOUT = 120   # секунд

# ── Загрузка промптов ─────────────────────────────────────────────────────────

def load_samples(path: Path) -> list[dict]:
    """
    Загружает example_prompts.json.
    Контекст сэмпла сериализуется и дописывается к тексту промпта —
    точно так же, как это делает run_eval.py при построении сообщений.
    """
    with open(path, encoding="utf-8") as f:
        samples = json.load(f)

    result = []
    for s in samples:
        prompt = s["prompt"]
        if s.get("context"):
            ctx_str = json.dumps(s["context"], ensure_ascii=False, indent=2)
            prompt += f"\n\nКонтекст:\n{ctx_str}"
        result.append({
            "id":            s["id"],
            "title":         s.get("title", ""),
            "prompt":        prompt,
            "expected_code": s.get("expected_code", ""),
        })
    return result


# ── Вызов агента ──────────────────────────────────────────────────────────────

def call_agent(url: str, prompt: str, timeout: int) -> dict:
    """
    POST /generate {"prompt": "..."} → {"code": "..."}.
    Никогда не бросает исключение — ошибки попадают в поле 'status'.
    """
    payload = {"prompt": prompt}
    t0 = time.perf_counter()
    try:
        resp = requests.post(url, json=payload, timeout=timeout)
        elapsed = time.perf_counter() - t0

        if resp.status_code == 200:
            data = resp.json()
            return {
                "elapsed_s": round(elapsed, 3),
                "status":    "ok",
                "http_code": 200,
                "code":      data.get("code", ""),
                "error":     None,
            }
        else:
            try:
                detail = resp.json().get("detail", resp.text[:200])
            except Exception:
                detail = resp.text[:200]
            return {
                "elapsed_s": round(elapsed, 3),
                "status":    "http_error",
                "http_code": resp.status_code,
                "code":      "",
                "error":     f"HTTP {resp.status_code}: {detail}",
            }

    except requests.exceptions.Timeout:
        elapsed = time.perf_counter() - t0
        return {
            "elapsed_s": round(elapsed, 3),
            "status":    "timeout",
            "http_code": None,
            "code":      "",
            "error":     f"Таймаут после {timeout}s",
        }
    except requests.exceptions.ConnectionError as exc:
        elapsed = time.perf_counter() - t0
        return {
            "elapsed_s": round(elapsed, 3),
            "status":    "error",
            "http_code": None,
            "code":      "",
            "error":     f"Нет соединения: {exc}",
        }
    except Exception as exc:
        elapsed = time.perf_counter() - t0
        return {
            "elapsed_s": round(elapsed, 3),
            "status":    "error",
            "http_code": None,
            "code":      "",
            "error":     str(exc),
        }


def check_health(url: str) -> bool:
    health_url = url.replace("/generate", "/health")
    try:
        r = requests.get(health_url, timeout=5)
        return r.status_code == 200
    except Exception:
        return False


def write_log_entry(log_path: Path, entry: dict) -> None:
    with open(log_path, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


def print_result(entry: dict, index: int, total: int) -> None:
    status = entry["status"]
    elapsed = entry["elapsed_s"]
    title = entry.get("title") or entry["prompt"][:50]

    if status == "ok":
        status_str = "\033[92mOK\033[0m"
        code_preview = entry["code"].replace("\n", " ")[:80]
        detail = f"→ {code_preview}"
    else:
        status_str = f"\033[91m{status.upper()}\033[0m"
        detail = f"→ {entry['error']}"

    print(f"  [{index:>2}/{total}] {status_str}  {elapsed:.2f}s  {title}")
    print(f"          {detail}")


# ── Точка входа ───────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="Прогон примерных промптов через REST API агента",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument(
        "--url", default=DEFAULT_URL,
        help=f"URL эндпоинта /generate (default: {DEFAULT_URL})",
    )
    parser.add_argument(
        "--samples", default=str(DEFAULT_SAMPLES),
        help=f"Путь к example_prompts.json (default: {DEFAULT_SAMPLES})",
    )
    parser.add_argument(
        "--log", default=str(DEFAULT_LOG),
        help=f"Путь к JSONL-файлу лога (default: {DEFAULT_LOG})",
    )
    parser.add_argument(
        "--timeout", type=int, default=DEFAULT_TIMEOUT,
        help=f"Таймаут запроса в секундах (default: {DEFAULT_TIMEOUT})",
    )
    parser.add_argument(
        "--delay", type=float, default=0.0,
        help="Пауза между запросами в секундах (default: 0)",
    )
    parser.add_argument(
        "--dry-run", action="store_true",
        help="Показать список промптов без вызова API",
    )
    args = parser.parse_args()

    # ── Загружаем промпты ─────────────────────────────────────────────────────
    samples_path = Path(args.samples)
    if not samples_path.exists():
        print(f"\033[91m[!] Файл не найден: {samples_path}\033[0m")
        sys.exit(1)

    prompts = load_samples(samples_path)
    print(f"Загружено {len(prompts)} промптов из {samples_path}")

    # ── Dry-run ───────────────────────────────────────────────────────────────
    if args.dry_run:
        print("\n--- Список промптов (dry-run, API не вызывается) ---")
        for p in prompts:
            print(f"  {p['id']:>2}. {p['title']}")
            print(f"      {p['prompt'][:100].replace(chr(10), ' ')}")
        sys.exit(0)

    # ── Проверяем доступность агента ──────────────────────────────────────────
    print(f"\nПроверяю доступность агента: {args.url} ...", end=" ", flush=True)
    if check_health(args.url):
        print("\033[92mOK\033[0m")
    else:
        print("\033[91mНЕДОСТУПЕН\033[0m")
        print("  Убедитесь, что проект запущен: make up")
        print("  Продолжаю — ошибки подключения будут записаны в лог.\n")

    # ── Создаём директорию лога если нужно ───────────────────────────────────
    log_path = Path(args.log)
    log_path.parent.mkdir(parents=True, exist_ok=True)

    # ── Основной цикл ─────────────────────────────────────────────────────────
    print(f"\nЗапускаю прогон → лог: {log_path}\n")
    total = len(prompts)
    ok_count = 0
    error_count = 0

    for i, p in enumerate(prompts, 1):
        result = call_agent(args.url, p["prompt"], args.timeout)

        entry = {
            "timestamp": datetime.now().strftime("%Y-%m-%dT%H:%M:%S"),
            "id":        p["id"],
            "title":     p["title"],
            "prompt":    p["prompt"],
            "code":      result["code"],
            "elapsed_s": result["elapsed_s"],
            "status":    result["status"],
            "http_code": result["http_code"],
        }
        if result["error"]:
            entry["error"] = result["error"]

        write_log_entry(log_path, entry)
        print_result(entry, i, total)

        if result["status"] == "ok":
            ok_count += 1
        else:
            error_count += 1

        if args.delay > 0 and i < total:
            time.sleep(args.delay)

    # ── Итог ──────────────────────────────────────────────────────────────────
    print(f"\n{'─' * 56}")
    print(f"Готово. OK: {ok_count}/{total}  Ошибок: {error_count}")
    print(f"Лог записан: {log_path}")


if __name__ == "__main__":
    main()
