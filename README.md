# LocalScript

Локальная агентная система для генерации Lua-кода на LowCode-платформе МТС.

Принимает задачу на естественном языке (RU/EN), итеративно генерирует и валидирует Lua-код — полностью локально, без интернета, на GPU с 8 GB VRAM.

---

## Быстрый старт

### GPU (рекомендуется)

```bash
docker-compose up
```

### CPU (медленнее, ~3–5 мин на генерацию)

```bash
docker-compose -f docker-compose.cpu.yml up
```

После запуска агент доступен на `http://localhost:8080`.

---

## Требования

| Компонент | Минимум |
|-----------|---------|
| Docker + Docker Compose v2 | обязательно |
| NVIDIA GPU | 8 GB VRAM (для GPU-режима) |
| NVIDIA Container Toolkit | для GPU-режима |
| RAM | 16 GB |
| Диск | ~10 GB (модель + образы) |
| ОС | Linux / macOS (CPU), Linux (GPU) |

---

## Модель

```bash
ollama pull hf.co/bartowski/Qwen2.5-Coder-7B-Instruct-GGUF:Q6_K_L
```

**Параметры инференса** (заданы в `agent/model_config.yml`):

```
num_ctx     = 4096
num_predict = 256
batch       = 1
parallel    = 1
temperature = 0.1
top_p       = 0.9
```

> `model-init` контейнер выполняет `ollama pull` автоматически при первом `docker-compose up`.  
> Повторный запуск безопасен — Ollama пропускает скачивание, если модель уже есть.

---

## Архитектура сервисов

```
docker-compose up
      │
      ├── ollama          :11434   LLM inference (Qwen2.5-Coder-7B-Instruct)
      ├── model-init               one-shot: ollama pull модели
      ├── agent           :8080    FastAPI — оркестратор цикла генерации
      ├── lua-sandbox     :8081    Java 21 + LuaJ — валидация и исполнение кода
      ├── qdrant          :6333    векторная БД для RAG
      └── corpus-init              one-shot: индексация RAG-корпуса в Qdrant
```

**Все сервисы работают внутри docker bridge-сети. Данные не покидают контур.**

---

## Варианты запуска

### Если локальная Ollama запущена — остановить перед запуском, чтобы избежать конфликта портов.
ollama stop  # или: sudo systemctl stop ollama (Linux)

docker-compose -f docker-compose.bundled.cpu.yml up --build

| Файл | Режим | Когда использовать |
|------|-------|--------------------|
| `docker-compose.yml` | GPU, модель качается при старте | основной сценарий |
| `docker-compose.cpu.yml` | CPU, модель качается при старте | нет NVIDIA GPU |

---

## API

### `POST /generate` — stateless генерация

```bash
curl -X POST http://localhost:8080/generate \
  -H "Content-Type: application/json" \
  -d '{"prompt": "Из списка email получи последний элемент"}'
```

```json
{"code": "local emails = wf.vars.emails\nif emails == nil or #emails == 0 then return nil end\nreturn emails[#emails]"}
```

### `POST /agent_generate` — агентный режим с диалогом

**Первый запрос:**
```bash
curl -X POST http://localhost:8080/agent_generate \
  -H "Content-Type: application/json" \
  -d '{"prompt": "отфильтруй массив"}'
```

```json
{
  "code": "",
  "session_id": "a1b2c3d4-...",
  "clarification": "Какое поле и условие использовать для фильтрации?",
  "iteration": 1
}
```

**Ответ на уточняющий вопрос:**
```bash
curl -X POST http://localhost:8080/agent_generate \
  -H "Content-Type: application/json" \
  -d '{"prompt": "отфильтруй массив", "session_id": "a1b2c3d4-...", "feedback": "оставь только элементы где поле active == true"}'
```

**Обратная связь на сгенерированный код:**
```bash
curl -X POST http://localhost:8080/agent_generate \
  -H "Content-Type: application/json" \
  -d '{"prompt": "...", "session_id": "a1b2c3d4-...", "feedback": "не хватает проверки на nil"}'
```

### `GET /health`

```bash
curl http://localhost:8080/health
# {"status": "ok"}
```

---

## RAG-корпус

База знаний хранится локально и включена в поставку:

```
agent/rag/corpus/
├── examples/    # примеры решения типовых задач
├── patterns/    # паттерны работы с массивами, строками, типами
├── platform/    # специфика LowCode Runtime: wf.vars, wf.initVariables, _utils
└── stdlib/      # разрешённые функции Lua 5.2
```

При старте `corpus-init` автоматически индексирует корпус в Qdrant (embedding-модель `BAAI/bge-small-en-v1.5`, hybrid retrieval).  
Повторный запуск идемпотентен — используется UUID-based upsert.

---

## Demo CLI

Интерактивная демонстрация пайплайна с отображением стадий:

```bash
pip install -m venv venv
source venv/bin/activate
pip install httpx rich
python cli/demo.py                          # интерактивный режим
python cli/demo.py "напиши bubble sort"     # одиночный запрос
```

---

## Оценка качества

```bash
pip install -m venv venv
source venv/bin/activate

pip install requests
# Прогон публичных тестовых задач
python eval/probe_agent.py

# Прогон с кастомными примерами
python eval/probe_agent.py --samples tests/public_samples.json --log eval/my_results.jsonl

# Бенчмарк pass@N по результатам прогона
python eval/run_eval.py
```

Тестовые задачи находятся в `tests/public_samples.json` (8 задач из публичной выборки).

---

## Переменные окружения

| Переменная | Значение по умолчанию | Описание |
|------------|----------------------|----------|
| `MODEL_NAME` | из `model_config.yml` | имя модели в Ollama |
| `OLLAMA_HOST` | `http://ollama:11434` | адрес Ollama |
| `SANDBOX_HOST` | `http://lua-sandbox:8081` | адрес Lua-sandbox |
| `QDRANT_URL` | `http://qdrant:6333` | адрес Qdrant |
| `RAG_ENABLED` | `true` | включить RAG-поиск |
| `LOG_LEVEL` | `INFO` | уровень логирования (`DEBUG`, `INFO`, `WARNING`) |

---

## Структура репозитория

```
.
├── agent/                  # FastAPI агент
│   ├── main.py             # эндпоинты /generate и /agent_generate
│   ├── agent_loop.py       # цикл: генерация → валидация → ревью → retry
│   ├── clarification_agent.py  # уточняющие вопросы
│   ├── review_agent.py     # LLM-ревью сгенерированного кода
│   ├── session_store.py    # in-memory сессии с TTL
│   ├── model_config.yml    # конфигурация модели и промпты
│   └── rag/                # RAG: embedder, retriever, индексатор, корпус
├── luasandbox/             # Java 21 + LuaJ sandbox (валидация и /execute)
├── cli/
│   └── demo.py             # интерактивный Demo CLI
├── eval/                   # инструменты оценки качества
├── tests/
│   └── public_samples.json # тестовые задачи
├── ollama-bundled/         # Dockerfile для air-gapped сборки с моделью
├── docker-compose.yml              # GPU, модель качается
├── docker-compose.cpu.yml          # CPU, модель качается
├── docker-compose.bundled.yml      # GPU, модель вшита
└── docker-compose.bundled.cpu.yml  # CPU, модель вшита
```

---

## Команда

**"Команда А"**: Камила Булгакова, Никита Евтух, Богдан Козлов, Мария Никитина, Николай Дмитриев
