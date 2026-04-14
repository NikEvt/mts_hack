#!/usr/bin/env python3
"""
Оценка качества модели на публичной выборке LocalScript.

Запуск (одна модель):
    python eval/run_eval.py
    python eval/run_eval.py --model qwen2.5-coder:3b-instruct-q8_0
    python eval/run_eval.py --from 3            # начать с задачи 3
    python eval/run_eval.py --only 1 2 6        # запустить только задачи 1, 2, 6
    python eval/run_eval.py --output results.json

Запуск по всем моделям из models_bench.yml:
    python eval/run_eval.py --bench
    python eval/run_eval.py --bench --bench-models eval/models_bench.yml
    python eval/run_eval.py --bench --bench-log eval/bench_results.jsonl

При --bench каждая модель:
  1. скачивается через Ollama API  (POST /api/pull)
  2. прогоняется на всей публичной выборке
  3. удаляется через Ollama API    (DELETE /api/delete)
  Результаты построчно дописываются в JSONL-лог.

Ctrl+C — прерывает цикл, выводит итоговую таблицу по уже обработанным задачам.
"""

import argparse
import json
import os
import signal
import sys
import time
from pathlib import Path

import requests
import yaml

BASE_DIR    = Path(__file__).parent.parent
EVAL_DIR    = Path(__file__).parent

# ── ANSI colours ────────────────────────────────────────────────────────────
GREEN  = "\033[92m"
RED    = "\033[91m"
YELLOW = "\033[93m"
CYAN   = "\033[96m"
BOLD   = "\033[1m"
RESET  = "\033[0m"

# ── Graceful interrupt ───────────────────────────────────────────────────────
_interrupted = False

def _handle_sigint(sig, frame):
    global _interrupted
    print(f"\n\n{YELLOW}[!] Ctrl+C — завершаем после текущей задачи...{RESET}")
    _interrupted = True

signal.signal(signal.SIGINT, _handle_sigint)


# ── Loaders ─────────────────────────────────────────────────────────────────
def load_config(path: Path) -> dict:
    with open(path) as f:
        return yaml.safe_load(f)


def load_samples(path: Path) -> list:
    with open(path) as f:
        return json.load(f)


def get_prompts(config: dict) -> dict:
    """Читаем промпты из конфига. Ключи: system, few_shot, fix."""
    return config.get("prompts", {})


# ── Prompt building ──────────────────────────────────────────────────────────
def build_messages(sample: dict, system_prompt: str, few_shot: str) -> list:
    system = system_prompt
    if few_shot:
        system += "\n\n" + few_shot

    user_content = sample["prompt"]
    if sample.get("context"):
        ctx_str = json.dumps(sample["context"], ensure_ascii=False, indent=2)
        user_content += f"\n\nКонтекст:\n{ctx_str}"

    return [
        {"role": "system", "content": system},
        {"role": "user",   "content": user_content},
    ]


def build_fix_messages(
    messages: list,
    raw_response: str,
    error_line: int | None,
    error_msg: str,
    fix_template: str,
) -> list:
    fix_prompt = fix_template.format(
        line=error_line or "?",
        message=error_msg,
        code=raw_response,
    )
    return messages + [
        {"role": "assistant", "content": raw_response},
        {"role": "user",      "content": fix_prompt},
    ]


# ── Preflight check ─────────────────────────────────────────────────────────
def check_model_ready(ollama_host: str, model: str) -> tuple[bool, str]:
    """Проверяет что Ollama запущена и модель скачана.

    Возвращает (ready, human_readable_status).
    """
    try:
        resp = requests.get(f"{ollama_host}/api/tags", timeout=5)
        resp.raise_for_status()
    except requests.exceptions.ConnectionError:
        return False, f"Ollama недоступна по адресу {ollama_host}. Запустите: make up"
    except Exception as e:
        return False, f"Ошибка при подключении к Ollama: {e}"

    available = [m["name"] for m in resp.json().get("models", [])]
    # Ollama может хранить тег как "model:tag" или без тега
    model_base = model.split(":")[0]
    found = any(m == model or m.startswith(model_base + ":") for m in available)
    if not found:
        names = ", ".join(available) if available else "—"
        return False, (
            f"Модель '{model}' не найдена в Ollama.\n"
            f"  Доступные: {names}\n"
            f"  Дождитесь окончания загрузки: docker compose logs -f model-init"
        )
    return True, "OK"


# ── Ollama call ──────────────────────────────────────────────────────────────
def call_ollama(messages: list, config: dict) -> tuple[str, float, dict]:
    """Возвращает (сырой_ответ, wall_time_сек, stats).

    stats содержит данные прямо из ответа Ollama:
      eval_tokens      — сгенерировано токенов
      prompt_tokens    — токенов в промпте
      tokens_per_sec   — скорость генерации (tok/s)
      gen_time_s       — чистое время генерации (без загрузки модели)
      total_time_s     — полное время запроса (из Ollama, не wall clock)
    """
    url = f"{config['ollama_host']}/api/chat"
    payload = {
        "model": config["model"],
        "messages": messages,
        "stream": False,
        "options": {
            "num_ctx":        config.get("num_ctx", 4096),
            "num_predict":    config.get("num_predict", 256),
            "temperature":    config.get("temperature", 0.1),
            "top_p":          config.get("top_p", 0.9),
            "repeat_penalty": config.get("repeat_penalty", 1.1),
        },
    }

    t0 = time.perf_counter()
    resp = requests.post(url, json=payload, timeout=120)
    wall_time = time.perf_counter() - t0

    resp.raise_for_status()
    data    = resp.json()
    content = data["message"]["content"]

    eval_dur_ns   = data.get("eval_duration", 0)
    eval_count    = data.get("eval_count", 0)
    prompt_count  = data.get("prompt_eval_count", 0)
    total_dur_ns  = data.get("total_duration", 0)

    stats = {
        "eval_tokens":    eval_count,
        "prompt_tokens":  prompt_count,
        "tokens_per_sec": eval_count / (eval_dur_ns / 1e9) if eval_dur_ns > 0 else 0.0,
        "gen_time_s":     eval_dur_ns / 1e9,
        "total_time_s":   total_dur_ns / 1e9,
    }
    return content, wall_time, stats


def get_vram(ollama_host: str) -> dict:
    """Запрашивает /api/ps — возвращает память занятую моделью.

    Возвращает словарь:
      vram_mb   — GPU VRAM (0 на CPU или Mac-Docker)
      total_mb  — полный размер модели в памяти
      backend   — "GPU" / "CPU"
      label     — строка для вывода пользователю
    """
    try:
        resp = requests.get(f"{ollama_host}/api/ps", timeout=5)
        resp.raise_for_status()
        models = resp.json().get("models", [])
        if models:
            m        = models[0]
            vram_mb  = round(m.get("size_vram", 0) / 1024 / 1024)
            total_mb = round(m.get("size", 0) / 1024 / 1024)
            backend  = "GPU" if vram_mb > 0 else "CPU"
            if vram_mb > 0:
                label = f"{vram_mb} MB VRAM (GPU)"
            elif total_mb > 0:
                label = f"{total_mb} MB RAM (CPU)"
            else:
                label = "н/д"
            return {"vram_mb": vram_mb, "total_mb": total_mb,
                    "backend": backend, "label": label}
    except Exception:
        pass
    return {"vram_mb": 0, "total_mb": 0, "backend": "unknown", "label": "н/д"}


# ── Code extraction ──────────────────────────────────────────────────────────
def extract_code(raw: str) -> str:
    """Вытаскивает Lua-код из ответа модели."""
    # ```lua ... ```
    if "```lua" in raw:
        start = raw.index("```lua") + 6
        end   = raw.index("```", start)
        return raw[start:end].strip()
    # ``` ... ```
    if raw.count("```") >= 2:
        start = raw.index("```") + 3
        end   = raw.index("```", start)
        return raw[start:end].strip()
    # lua{ ... }lua
    if "lua{" in raw and "}lua" in raw:
        start = raw.index("lua{") + 4
        end   = raw.index("}lua", start)
        return raw[start:end].strip()
    # Весь ответ, убираем строки-предисловия
    skip = ("here ", "this ", "the ", "sure", "of course", "i'll", "i will",
            "below", "certainly", "вот ", "конечно")
    lines = [l for l in raw.strip().splitlines()
             if not l.lower().strip().startswith(skip)]
    return "\n".join(lines).strip()


# ── Comparison ───────────────────────────────────────────────────────────────
def normalize(code: str) -> str:
    return " ".join(code.split())


def exact_match(generated: str, expected: str) -> bool:
    return normalize(generated) == normalize(expected)


# ── Output helpers ───────────────────────────────────────────────────────────
SEP = "─" * 64

def print_header(config: dict, n_samples: int, vram: dict):
    vram_str = vram["label"]
    print(f"\n{BOLD}LocalScript — оценка модели{RESET}")
    print(f"  Модель  : {CYAN}{config['model']}{RESET}")
    print(f"  Ollama  : {config['ollama_host']}")
    print(f"  VRAM    : {vram_str}")
    print(f"  Задач   : {n_samples}")
    print(f"  num_ctx : {config.get('num_ctx')}  "
          f"num_predict : {config.get('num_predict')}  "
          f"temp : {config.get('temperature')}")
    print(SEP)


def print_task_result(sample: dict, generated: str, passed: bool,
                      elapsed: float, attempt: int, stats: dict):
    status = f"{GREEN}PASS{RESET}" if passed else f"{RED}FAIL{RESET}"
    retry_note = f"  (попытка {attempt})" if attempt > 1 else ""
    tps = stats.get("tokens_per_sec", 0)
    tok = stats.get("eval_tokens", 0)
    gen_t = stats.get("gen_time_s", elapsed)

    print(f"\n[{sample['id']}] {BOLD}{sample['title']}{RESET}  {status}  "
          f"{gen_t:.2f}s  {tps:.1f} tok/s  ({tok} tok){retry_note}")
    print(f"  Промпт   : {sample['prompt'][:70]}{'…' if len(sample['prompt']) > 70 else ''}")
    print(f"  Ожидалось: {sample['expected_code'][:100].replace(chr(10), ' ')}")
    print(f"  Получено : {generated[:100].replace(chr(10), ' ')}")


def print_summary(results: list, total_elapsed: float, vram: dict):
    passed     = sum(r["passed"] for r in results)
    total_tok  = sum(r.get("eval_tokens", 0) for r in results)
    avg_tps    = (
        sum(r.get("tokens_per_sec", 0) for r in results) / len(results)
        if results else 0
    )
    vram_str   = vram["label"]

    print(f"\n{SEP}")
    print(f"{BOLD}ИТОГО: {GREEN if passed == len(results) else YELLOW}"
          f"{passed}/{len(results)}{RESET}{BOLD} задач прошло{RESET}  "
          f"({total_elapsed:.1f}s  |  {total_tok} токенов  |  ср. {avg_tps:.1f} tok/s  |  VRAM {vram_str})")
    print(f"\n{'#':>3}  {'Задача':<34}  {'Ст':>2}  {'Время':>6}  {'tok/s':>6}  {'Токенов':>7}  {'Попыток':>7}")
    print("─" * 72)
    for r in results:
        st  = f"{GREEN}OK{RESET}" if r["passed"] else f"{RED}--{RESET}"
        tps = r.get("tokens_per_sec", 0)
        tok = r.get("eval_tokens", 0)
        print(f"{r['id']:>3}  {r['title']:<34}  {st}  "
              f"{r['elapsed']:>5.2f}s  {tps:>5.1f}  {tok:>7}  {r['attempts']:>7}")
    print(SEP)


# ── Main eval loop ───────────────────────────────────────────────────────────
def run_eval(args, config: dict, samples: list):
    prompts      = get_prompts(config)
    system_prompt = prompts.get("system", "").strip()
    few_shot      = prompts.get("few_shot", "").strip()
    fix_template  = prompts.get("fix", "").strip()

    ready, status = check_model_ready(config["ollama_host"], config["model"])
    if not ready:
        print(f"\n{RED}[!] Модель не готова:{RESET} {status}\n")
        return []

    vram = get_vram(config["ollama_host"])
    print_header(config, len(samples), vram)

    results     = []
    total_start = time.perf_counter()

    for sample in samples:
        if _interrupted:
            break

        sid = sample["id"]
        if sid < args.start_from:
            continue
        if args.only and sid not in args.only:
            continue

        print(f"\n[{sid}/{len(samples)}] {sample['title']} — генерирую...", end="", flush=True)

        messages  = build_messages(sample, system_prompt, few_shot)
        generated = ""
        passed    = False
        elapsed   = 0.0
        attempt   = 0
        error_msg = ""
        agg_stats: dict = {}   # накапливаем stats последней попытки

        try:
            for attempt in range(1, config.get("max_retries", 3) + 1):
                if _interrupted:
                    break

                if attempt > 1:
                    print(f" retry {attempt}...", end="", flush=True)
                    messages = build_fix_messages(
                        messages, generated, None, error_msg, fix_template
                    )

                raw, t, stats = call_ollama(messages, config)
                elapsed += t
                agg_stats = stats          # берём метрики последней попытки
                generated = extract_code(raw)

                # Полноценная валидация — через lua-sandbox (sprint 2)
                passed = exact_match(generated, sample["expected_code"])
                if passed:
                    break

                error_msg = "Output does not match expected. Review and correct."

        except requests.exceptions.ConnectionError:
            print(f"\n\n{RED}[ERROR] Нет соединения с Ollama: {config['ollama_host']}{RESET}")
            print(f"  Запустите: make up")
            break
        except KeyboardInterrupt:
            break
        except Exception as exc:
            print(f"\n  {RED}[ERROR]{RESET} {exc}")
            generated = f"ERROR: {exc}"
            passed    = False

        result = {
            "id":             sid,
            "title":          sample["title"],
            "prompt":         sample["prompt"],
            "expected_code":  sample["expected_code"],
            "generated_code": generated,
            "passed":         passed,
            "elapsed":        round(elapsed, 3),
            "attempts":       attempt,
            "eval_tokens":    agg_stats.get("eval_tokens", 0),
            "prompt_tokens":  agg_stats.get("prompt_tokens", 0),
            "tokens_per_sec": round(agg_stats.get("tokens_per_sec", 0), 1),
            "gen_time_s":     round(agg_stats.get("gen_time_s", elapsed), 3),
        }
        results.append(result)
        print_task_result(sample, generated, passed, elapsed, attempt, agg_stats)

        if _interrupted:
            break

    total_elapsed = time.perf_counter() - total_start

    # Обновляем VRAM после прогона (модель точно загружена)
    vram = get_vram(config["ollama_host"])

    if results:
        print_summary(results, total_elapsed, vram)

    if args.output and results:
        out_path = Path(args.output)
        payload  = {"vram": vram, "config": config, "results": results}
        out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2))
        print(f"\nРезультаты сохранены: {out_path}")

    return results


# ── Bench helpers (pull / delete via Ollama API) ─────────────────────────────

def pull_model(ollama_host: str, model: str) -> bool:
    """Скачивает модель через Ollama API. Возвращает True при успехе."""
    print(f"\n{CYAN}[bench] Скачиваю {model} ...{RESET}", flush=True)
    try:
        resp = requests.post(
            f"{ollama_host}/api/pull",
            json={"name": model, "stream": False},
            timeout=1800,   # 30 мин — большие модели долго грузятся
        )
        resp.raise_for_status()
        data = resp.json()
        status = data.get("status", "")
        print(f"  {GREEN}pull OK:{RESET} {status}")
        return True
    except Exception as exc:
        print(f"  {RED}[ERROR] pull failed: {exc}{RESET}")
        return False


def delete_model(ollama_host: str, model: str) -> None:
    """Удаляет модель через Ollama API для освобождения места на диске."""
    print(f"{CYAN}[bench] Удаляю {model} ...{RESET}", flush=True)
    try:
        resp = requests.delete(
            f"{ollama_host}/api/delete",
            json={"name": model},
            timeout=30,
        )
        resp.raise_for_status()
        print(f"  {GREEN}delete OK{RESET}")
    except Exception as exc:
        print(f"  {YELLOW}[WARN] delete failed: {exc}{RESET}")


def load_bench_models(path: Path) -> list[dict]:
    """Читает список моделей из YAML-файла models_bench.yml."""
    with open(path) as f:
        data = yaml.safe_load(f)
    return data.get("models", [])


def append_bench_log(log_path: Path, entry: dict) -> None:
    """Дописывает одну запись (одна модель) в JSONL-файл лога."""
    with open(log_path, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    print(f"  {CYAN}Лог обновлён:{RESET} {log_path}")


def print_bench_summary(bench_results: list) -> None:
    """Итоговая таблица сравнения моделей после bench-прогона."""
    if not bench_results:
        return
    print(f"\n{BOLD}{'═' * 80}{RESET}")
    print(f"{BOLD}BENCH ИТОГ — сравнение моделей{RESET}")
    print(f"{'═' * 80}")
    hdr = f"{'Модель':<45}  {'Pass':>4}  {'Avg tok/s':>9}  {'Avg time':>8}  {'VRAM':>10}"
    print(hdr)
    print("─" * 80)
    for b in sorted(bench_results, key=lambda x: -x["pass_count"]):
        name     = b["model"][:44]
        passed   = b["pass_count"]
        total    = b["total_count"]
        tps      = b["avg_tokens_per_sec"]
        avg_t    = b["avg_elapsed_s"]
        vram     = b["vram_label"]
        color    = GREEN if passed == total else (YELLOW if passed > 0 else RED)
        print(f"{name:<45}  {color}{passed:>2}/{total:<2}{RESET}  "
              f"{tps:>8.1f}  {avg_t:>7.2f}s  {vram:>10}")
    print("═" * 80)


def run_bench(args, config: dict, samples: list) -> None:
    """Прогоняет все модели из models_bench.yml последовательно."""
    bench_models_path = Path(args.bench_models)
    if not bench_models_path.exists():
        print(f"{RED}[!] Файл моделей не найден: {bench_models_path}{RESET}")
        sys.exit(1)

    bench_model_list = load_bench_models(bench_models_path)
    if not bench_model_list:
        print(f"{RED}[!] Список моделей пуст в {bench_models_path}{RESET}")
        sys.exit(1)

    log_path = Path(args.bench_log)
    log_path.parent.mkdir(parents=True, exist_ok=True)

    print(f"\n{BOLD}LocalScript — bench по {len(bench_model_list)} моделям{RESET}")
    print(f"  Лог      : {log_path}")
    print(f"  Выборка  : {len(samples)} задач")
    print(SEP)

    bench_results = []

    for model_info in bench_model_list:
        if _interrupted:
            break

        model_name = model_info["name"]
        print(f"\n{BOLD}{'─' * 64}{RESET}")
        print(f"{BOLD}[bench] Модель: {CYAN}{model_name}{RESET}")
        print(f"  VRAM est : {model_info.get('vram_estimate_gb', '?')} GB")
        print(f"  Note     : {model_info.get('note', '')}")

        # 1. Скачать модель
        ok = pull_model(config["ollama_host"], model_name)
        if not ok:
            entry = {
                "model":              model_name,
                "status":             "pull_failed",
                "timestamp":          time.strftime("%Y-%m-%dT%H:%M:%S"),
                "vram_estimate_gb":   model_info.get("vram_estimate_gb"),
                "note":               model_info.get("note", ""),
            }
            append_bench_log(log_path, entry)
            continue

        # 2. Прогнать eval
        bench_config        = dict(config)
        bench_config["model"] = model_name

        # Подготовим args-like объект для run_eval
        class _BenchArgs:
            start_from = 1
            only       = None
            output     = None  # не сохраняем отдельные JSON для каждой модели

        results = run_eval(_BenchArgs(), bench_config, samples)

        # 3. Удалить модель
        delete_model(config["ollama_host"], model_name)

        if not results:
            entry = {
                "model":            model_name,
                "status":           "eval_failed",
                "timestamp":        time.strftime("%Y-%m-%dT%H:%M:%S"),
                "vram_estimate_gb": model_info.get("vram_estimate_gb"),
                "note":             model_info.get("note", ""),
            }
            append_bench_log(log_path, entry)
            continue

        passed      = sum(r["passed"] for r in results)
        total       = len(results)
        avg_tps     = sum(r.get("tokens_per_sec", 0) for r in results) / total
        avg_elapsed = sum(r["elapsed"] for r in results) / total
        vram_info   = results[-1].get("vram_label", "н/д") if results else "н/д"

        # Получаем свежие данные VRAM из последнего get_vram (они не в results)
        # Поэтому дёрнем ещё раз — модель уже удалена, но в логе будет метка
        vram_now    = get_vram(config["ollama_host"])

        entry = {
            "model":              model_name,
            "status":             "ok",
            "timestamp":          time.strftime("%Y-%m-%dT%H:%M:%S"),
            "vram_estimate_gb":   model_info.get("vram_estimate_gb"),
            "vram_peak_mb":       vram_now.get("vram_mb", 0),
            "vram_label":         vram_now.get("label", "н/д"),
            "note":               model_info.get("note", ""),
            "pass_count":         passed,
            "total_count":        total,
            "pass_rate":          round(passed / total, 3) if total else 0,
            "avg_tokens_per_sec": round(avg_tps, 1),
            "avg_elapsed_s":      round(avg_elapsed, 3),
            "config": {
                "num_ctx":     bench_config.get("num_ctx"),
                "num_predict": bench_config.get("num_predict"),
                "temperature": bench_config.get("temperature"),
            },
            "results": results,
        }
        append_bench_log(log_path, entry)

        bench_results.append({
            "model":              model_name,
            "pass_count":         passed,
            "total_count":        total,
            "avg_tokens_per_sec": round(avg_tps, 1),
            "avg_elapsed_s":      round(avg_elapsed, 3),
            "vram_label":         vram_now.get("label", "н/д"),
        })

        if _interrupted:
            break

    print_bench_summary(bench_results)
    print(f"\n{GREEN}Лог сохранён:{RESET} {log_path}\n")


# ── Entry point ──────────────────────────────────────────────────────────────
def main():
    parser = argparse.ArgumentParser(
        description="Оценка модели на публичной выборке LocalScript",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument("--model",       help="Имя модели (переопределяет model_config.yml)")
    parser.add_argument("--ollama-host", help="URL Ollama API (напр. http://localhost:11434)")
    parser.add_argument("--num-predict", type=int, help="Макс. токенов в ответе")
    parser.add_argument("--temperature", type=float, help="Temperature (0.0–1.0)")
    parser.add_argument("--samples",
                        default=str(BASE_DIR / "tests" / "public_samples.json"),
                        help="Путь к public_samples.json")
    parser.add_argument("--config",
                        default=str(BASE_DIR / "agent" / "model_config.yml"),
                        help="Путь к model_config.yml")
    parser.add_argument("--output",      help="Сохранить результаты в JSON-файл")
    parser.add_argument("--from", dest="start_from", type=int, default=1,
                        help="Начать с задачи N (1-based, по умолчанию 1)")
    parser.add_argument("--only", type=int, nargs="+",
                        help="Запустить только задачи с указанными номерами")
    args = parser.parse_args()

    config = load_config(Path(args.config))

    # CLI overrides
    if args.model:        config["model"]        = args.model
    if args.ollama_host:  config["ollama_host"]  = args.ollama_host
    if args.num_predict:  config["num_predict"]  = args.num_predict
    if args.temperature:  config["temperature"]  = args.temperature

    samples = load_samples(Path(args.samples))

    results = run_eval(args, config, samples)

    passed = sum(r["passed"] for r in results)
    sys.exit(0 if passed == len(results) else 1)


if __name__ == "__main__":
    main()
