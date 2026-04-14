#!/usr/bin/env python3
"""
Скачивает модель, указанную в model_config.yml, в локальный Ollama.
Используется сервисом model-init в docker-compose.
"""
import sys

import httpx

from config import load_config


def main() -> None:
    cfg = load_config()
    print(f"Pulling model: {cfg.model}", flush=True)
    try:
        resp = httpx.post(
            f"{cfg.ollama_host}/api/pull",
            json={"name": cfg.model, "stream": False},
            timeout=1800,
        )
        resp.raise_for_status()
    except Exception as exc:
        print(f"Failed to pull model '{cfg.model}': {exc}", file=sys.stderr)
        sys.exit(1)
    print(f"Model {cfg.model} ready.", flush=True)


if __name__ == "__main__":
    main()
