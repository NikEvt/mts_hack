# LocalScript — LLM-агент генерации Lua-кода

LowCode-платформа MTS. Агент принимает задачу на естественном языке и возвращает готовый Lua-код.

## Быстрый старт

```bash
# GPU (Nvidia)
make up-gpu

# CPU / Mac
make up
```

Сервис поднимается по адресу `http://localhost:8080`.

```bash
curl -X POST http://localhost:8080/generate \
  -H "Content-Type: application/json" \
  -d '{"prompt": "Из полученного списка email получи последний."}'
# {"code":"return wf.vars.emails[#wf.vars.emails]"}
```

Полный стек с Lua-sandbox:

```bash
make up-full        # CPU
make up-full-gpu    # GPU
```

---

## API

### `POST /generate`

```json
// Request
{ "prompt": "Задача на русском или английском" }

// Response
{ "code": "return wf.vars.x + 1" }
```

### `GET /health`

```json
{ "status": "ok" }
```

---

## Архитектура

```
User / LowCode Platform
        │  POST /generate {prompt}
        ▼
┌────────────────────────────────────────────────┐
│            Agent  (FastAPI :8080)              │
│                                                │
│  AgentLoop                                     │
│    1. QueryNormaliser  → NormalisedQuery       │
│    2. HybridRetriever  ──────────────────────► Qdrant :6333
│    3. Build prompt (system + RAG + few-shot)   │
│    4. OllamaClient.chat() ──────────────────► Ollama :11434
│    5. extract_lua_code()                       │
│    6. Sandbox /validate ────────────────────► LuaSandbox :8081
│    7. ReviewAgent.review() ─────────────────► Ollama :11434
│    8. retry loop (до 3 попыток)               │
│                                                │
│  → return { "code": "..." }                    │
└────────────────────────────────────────────────┘
```

### Компоненты

#### Agent (Python / FastAPI)

Точка входа. Инициализирует все зависимости при старте — все они опциональны (graceful degradation).

#### AgentLoop

Итерационный цикл генерации:

| Шаг | Действие |
|-----|----------|
| 1 | Нормализовать запрос (`QueryNormaliser`) |
| 2 | Получить релевантные сниппеты из RAG |
| 3 | Собрать `system prompt` + few-shot + задача |
| 4 | Вызов LLM → сырой текст |
| 5 | `extract_lua_code()` — вырезать код из ответа |
| 6 | Lua-sandbox: синтаксическая валидация |
| 7 | ReviewAgent: семантическая проверка (решает ли код задачу?) |
| 8 | При ошибке — добавить фидбек в prompt и повторить |

Максимум 3 попытки. Всегда возвращает код — в худшем случае последний сгенерированный вариант.

#### RAG (Retrieval-Augmented Generation)

- **Embedder**: `BAAI/bge-small-en-v1.5` (CPU, чтобы GPU оставался под Ollama)
- **HybridRetriever**: dense (семантический) + sparse (BM25), слияние через Reciprocal Rank Fusion
- **Qdrant**: векторная БД, коллекция `lua_rag`
- **Corpus**: Lua-сниппеты по четырём категориям:
  - `rag/corpus/platform/` — `wf.vars`, `_utils`, API платформы
  - `rag/corpus/patterns/` — datetime, array ops, error handling, алгоритмы
  - `rag/corpus/stdlib/` — math, string, table, type conversion
  - `rag/corpus/examples/` — примеры из публичной выборки, edge cases

#### ReviewAgent

Отдельный LLM-вызов с ролью ревьюера. Проверяет, что сгенерированный код решает именно то, что написано в задаче. Отвечает `APPROVED` или `REJECTED + комментарии`. При ошибке связи — возвращает APPROVED, не блокирует пайплайн.

#### Lua Sandbox (Java / LuaJ)

Синтаксическая валидация кода через `POST /validate`. Эмулирует LowCode-окружение (`wf.vars`, `_utils.array`). Если недоступен — код считается валидным.

#### Ollama + модель

- **Основная**: `hf.co/bartowski/Qwen2.5-Coder-7B-Instruct-GGUF:Q6_K_L` (~4.5 GB VRAM)
- **Запасная**: `qwen2.5-coder:3b-instruct-q8_0` (если 7B не влезает в VRAM)
- `temperature: 0.1` — детерминированный вывод
- `num_predict: 256` для генерации, `128` для ревью

#### CLI (Java)

`LuaCLI` — консольный клиент для локального вызова агента. `HttpCodeGenerator` отправляет запрос на сервис, `MockCodeGenerator` — заглушка для разработки.

---

## Инфраструктура

```
ollama       GPU/CPU, хранит модели в volume
model-init   one-shot: скачивает модель из model_config.yml
corpus-init  one-shot: индексирует RAG corpus в Qdrant
qdrant       векторная БД, persistent volume
lua-sandbox  опционально (--profile full)
agent        стартует последним, зависит от всех
```

Все зависимости опциональны: агент деградирует до режима без RAG, без sandbox, без ревью.

---

## Конфигурация

Все параметры — модель, промпты, RAG — в одном файле [`agent/model_config.yml`](agent/model_config.yml).

Изменения сразу подхватываются агентом и eval-скриптом.

Ключевые параметры:

```yaml
model: hf.co/bartowski/Qwen2.5-Coder-7B-Instruct-GGUF:Q6_K_L
num_ctx: 4096
temperature: 0.1
max_retries: 3

rag:
  enabled: true
  top_k: 5
  score_threshold: 0.45
```

Переменные окружения для docker-compose:

| Переменная | По умолчанию | Описание |
|------------|-------------|----------|
| `OLLAMA_HOST` | `http://ollama:11434` | Адрес Ollama |
| `SANDBOX_HOST` | `http://lua-sandbox:8081` | Адрес Lua-sandbox |
| `QDRANT_URL` | `http://qdrant:6333` | Адрес Qdrant |
| `RAG_ENABLED` | `true` | Включить RAG |
| `LOG_LEVEL` | `INFO` | Уровень логов |

---

## Eval

```bash
make eval        # публичная выборка (все задачи)
make eval-quick  # только задачи 1 и 2
```

---

## Структура репозитория

```
localscript/
├── agent/
│   ├── main.py              # FastAPI: POST /generate
│   ├── agent_loop.py        # цикл генерации → валидация → ревью → исправление
│   ├── review_agent.py      # LLM-ревьюер сгенерированного кода
│   ├── llm_client.py        # Ollama client
│   ├── code_parser.py       # извлечение кода из ответа LLM
│   ├── config.py            # загрузка model_config.yml
│   ├── model_config.yml     # единый конфиг модели и промптов
│   ├── prompts/             # system prompt, few-shot, fix, review
│   └── rag/
│       ├── indexer.py       # индексация corpus в Qdrant
│       ├── retriever.py     # HybridRetriever (dense + BM25 + RRF)
│       ├── embedder.py      # BAAI/bge-small-en-v1.5
│       ├── query_normaliser.py
│       └── corpus/          # platform/, patterns/, stdlib/, examples/
├── luasandbox/              # Java + LuaJ: /validate, /health
├── cli/                     # Java CLI-клиент
├── tests/
│   ├── public_samples.json  # публичная выборка
│   └── example_prompts.json
├── docs/
│   ├── LocalScript_Architecture.md
│   └── localscript-openapi.yaml
├── docker-compose.yml
├── docker-compose.gpu.yml
├── Makefile
└── README.md
```

---

## Правила LowCode-платформы

Скрипты выполняются в изолированной среде LuaJ 5.2:

- Переменные платформы: `wf.vars.*`, `wf.initVariables.*`
- Создание массива: `local arr = _utils.array.new()`
- Пометить переменную как массив: `_utils.array.markAsArray(arr)`
- Обязателен `return <result>` в конце
- Запрещены: `os`, `io`, `loadfile`, `dofile`, `debug`, `require`
- Разрешены: `math`, `string`, `table`, `pairs`, `ipairs`, `tonumber`, `tostring`, `type`, `pcall`, `error`
- Нельзя использовать `//` (целочисленное деление) и побитовые операторы `&|~` — LuaJ runtime
- Нельзя использовать JsonPath (`$.`-синтаксис) — только прямой доступ: `wf.vars.field`
