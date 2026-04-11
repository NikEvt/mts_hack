# LocalScript — Архитектура, контракты, спринты

---

## 1. Ключевые открытия из спеки и публичной выборки

### API — максимально простой
```
POST /generate
Request:  { "prompt": "..." }
Response: { "code": "..." }
```
Никаких сессий, итераций, статусов наружу. Жюри отправляет prompt, получает code. Всё.

### Домен — LowCode-платформа (НЕ общий Lua)
Код работает внутри LowCode-движка со своими правилами:
- Переменные лежат в `wf.vars.*` и `wf.initVariables.*`
- Массивы создаются через `_utils.array.new()` и `_utils.array.markAsArray(arr)`
- Скрипт оборачивается в `lua{...}lua` внутри JSON
- Код должен возвращать значение через `return`
- Запрещены: `os`, `io`, `loadfile`, `dofile`, `debug`
- Разрешены: `math`, `string`, `table`, `pairs`, `ipairs`, `tonumber`, `tostring`, `type`
- Lua 5.5

### Типичные задачи (из публичной выборки)
1. Доступ к элементам массива (`wf.vars.emails[#wf.vars.emails]`)
2. Инкремент счётчика (`wf.vars.try_count_n + 1`)
3. Очистка полей в таблицах (оставить только нужные ключи)
4. Парсинг/форматирование дат (YYYYMMDD → ISO 8601)
5. Проверка и приведение типов (ensureArray)
6. Фильтрация массивов по условию
7. Дополнение существующего кода
8. Конвертация ISO 8601 → Unix timestamp (без os.time!)

**Вывод:** модель должна знать домен `wf.vars`, `_utils.array`, паттерны работы со строками/таблицами без стандартной библиотеки `os`.

---

## 2. Архитектура

```
┌─────────────────────────────────────────────────────────────┐
│                      Docker Compose                         │
│                                                             │
│                 ┌───────────┐    ┌──────────┐               │
│    Жюри ──────▶│  Python   │───▶│  Ollama  │               │
│   POST /generate│  Agent    │    │  LLM     │               │
│                │  + FastAPI │◀───│          │               │
│                │           │    └──────────┘               │
│                │  Никита     │     :11434                     │
│                │           │                                │
│                │           │───▶┌──────────┐               │
│                │           │    │ Lua      │               │
│                │           │◀───│ Sandbox  │               │
│                └───────────┘    │ (Java)   │               │
│                 :8080           │Богдан    │               │
│                                 │+Коля     │               │
│                                 │:8081     │               │
│                                 └──────────┘               │
│                                                             │
│  Маша: docker-compose, презентация                          │
│  Кэм: healthcheck, интеграционные тесты, надёжность        │
└─────────────────────────────────────────────────────────────┘
```

### Упрощение: gateway не нужен
OpenAPI требует один эндпоинт `POST /generate` на порту 8080. FastAPI в Python-агенте слушает на 8080 напрямую. Отдельный Java gateway — лишнее звено.

**Кэм** вместо gateway занимается: интеграционными тестами, healthcheck'ами, отказоустойчивостью (retry, graceful degradation), помогает Богдану+Коле с sandbox.

### Сервисы

| Сервис      | Технология              | Порт  | Ответственный  |
|-------------|-------------------------|-------|----------------|
| agent       | Python, FastAPI, LangGraph | 8080  | Никита           |
| lua-sandbox | Java + LuaJ             | 8081  | Богдан + Коля  |
| ollama      | Ollama                  | 11434 | —              |

---

## 3. Контракт: Внешний API (то, что дёргает жюри)

Строго по `localscript-openapi.yaml`:

### POST `http://localhost:8080/generate`

**Request:**
```json
{
  "prompt": "Из полученного списка email получи последний."
}
```

**Response:**
```json
{
  "code": "return wf.vars.emails[#wf.vars.emails]"
}
```

Больше ничего. Поле `prompt` — обязательное. Поле `code` — обязательное. Статус 200.

> **Никита:** FastAPI эндпоинт. Внутри — весь agent loop (генерация, валидация, retry). Наружу — только финальный код.

---

## 4. Контракт: Agent → Lua Sandbox (внутренний)

### POST `http://lua-sandbox:8081/execute`

**Request:**
```json
{
  "code": "return wf.vars.emails[#wf.vars.emails]",
  "context": {
    "wf": {
      "vars": {
        "emails": ["user1@example.com", "user2@example.com"]
      }
    }
  },
  "timeout_ms": 5000
}
```

**Response (успех):**
```json
{
  "success": true,
  "stdout": "user2@example.com",
  "error": null
}
```

**Response (ошибка):**
```json
{
  "success": false,
  "stdout": "",
  "error": {
    "type": "syntax | runtime | timeout | sandbox_violation",
    "message": "attempt to call a nil value",
    "line": 3
  }
}
```

> **Богдан + Коля:**
> - Sandbox ОБЯЗАН эмулировать LowCode-окружение: `wf.vars`, `wf.initVariables`, `_utils.array.new()`, `_utils.array.markAsArray()`
> - `error.message` — одна строка, не стектрейс (экономим токены)
> - Таймаут 5 секунд, убивать бесконечные циклы

### POST `http://lua-sandbox:8081/validate`

Только синтаксическая проверка (без context).

**Request:** `{ "code": "..." }`
**Response:** `{ "valid": true/false, "error": { "message": "...", "line": N } }`

---

## 5. Agent Loop (Никита)

```
  POST /generate { prompt }
         │
         ▼
  ┌──────────────┐
  │ Построить    │──── system prompt + domain knowledge
  │ промпт       │     + few-shot примеры из выборки
  └──────┬───────┘
         ▼
  ┌──────────────┐
  │ Ollama       │──── num_ctx=4096, num_predict=256
  │ генерация    │
  └──────┬───────┘
         ▼
  ┌──────────────┐
  │ Парсинг кода │──── извлечь код из ответа LLM
  └──────┬───────┘
         ▼
  ┌──────────────┐     success ──▶ return { code }
  │ Sandbox      │
  │ /validate    │     error ──▶ добавить ошибку в промпт
  └──────┬───────┘               ▼
         │                  retry (max 3)
         │                       │
         └───────────────────────┘
```

### Стратегия промптинга

**System prompt (сжатый, ~300 токенов):**
```
You are a Lua code generator for a LowCode platform.

Rules:
- Variables are in wf.vars.* and wf.initVariables.*
- Create arrays with _utils.array.new()
- Mark existing vars as arrays with _utils.array.markAsArray(arr)
- Use return to output result
- No os, io, loadfile, dofile, debug
- Lua 5.5

Output ONLY valid Lua code. No explanations, no markdown.
```

**Few-shot примеры (вшить 2-3 из публичной выборки):**
```
Task: Из полученного списка email получи последний.
Code: return wf.vars.emails[#wf.vars.emails]

Task: Увеличивай значение переменной try_count_n на каждой итерации
Code: return wf.vars.try_count_n + 1
```

**При retry:**
```
Fix this Lua code. Error at line {line}: {message}
Output ONLY corrected code.

{previous_code}
```

### Парсинг ответа LLM
1. Ищем блок между ` ```lua ` и ` ``` `
2. Если нет — ищем между `lua{` и `}lua`
3. Если нет — берём весь ответ, убираем строки без кода (начинающиеся с "Here", "This" и т.д.)

---

## 6. Модель

**Основной:** `qwen2.5-coder:7b-instruct-q4_K_M`
- ~4.5 GB VRAM, с контекстом 4096 → ~6-7 GB, вписывается в 8 GB
- Хороший Lua, понимает русский

**Запасной:** `qwen2.5-coder:3b-instruct-q8_0` (если 7B не влезет)

**README должен содержать:**
```
ollama pull qwen2.5-coder:7b-instruct-q4_K_M
```

---

## 7. docker-compose.yml (Маша)

```yaml
version: "3.8"

services:
  ollama:
    image: ollama/ollama:latest
    deploy:
      resources:
        reservations:
          devices:
            - driver: nvidia
              count: 1
              capabilities: [gpu]
    volumes:
      - ollama_data:/root/.ollama
    ports:
      - "11434:11434"
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:11434/api/tags"]
      interval: 10s
      timeout: 5s
      retries: 5

  model-init:
    image: curlimages/curl:latest
    depends_on:
      ollama:
        condition: service_healthy
    entrypoint: >
      sh -c "curl -X POST http://ollama:11434/api/pull
      -d '{\"name\":\"qwen2.5-coder:7b-instruct-q4_K_M\"}'"
    restart: "no"

  lua-sandbox:
    build: ./lua-sandbox
    ports:
      - "8081:8081"
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:8081/health"]
      interval: 5s
      timeout: 3s
      retries: 3

  agent:
    build: ./agent
    ports:
      - "8080:8080"
    environment:
      OLLAMA_HOST: http://ollama:11434
      SANDBOX_HOST: http://lua-sandbox:8081
      MODEL_NAME: qwen2.5-coder:7b-instruct-q4_K_M
    depends_on:
      ollama:
        condition: service_healthy
      lua-sandbox:
        condition: service_healthy
      model-init:
        condition: service_completed_successfully

volumes:
  ollama_data:
```

**Однострочный запуск:** `docker-compose up --build`

---

## 8. Структура репозитория

```
localscript/
├── docker-compose.yml              # Маша
├── README.md                       # Маша + все
├── agent/                          # Никита
│   ├── Dockerfile
│   ├── requirements.txt
│   ├── main.py                     # FastAPI: POST /generate
│   ├── agent_loop.py               # generate → validate → fix cycle
│   ├── llm_client.py               # Ollama wrapper
│   ├── code_parser.py              # извлечение кода из ответа LLM
│   └── prompts/
│       ├── system.txt              # system prompt с domain knowledge
│       ├── few_shot_examples.txt   # примеры из публичной выборки
│       └── fix.txt                 # промпт для исправления
├── lua-sandbox/                    # Богдан + Коля + Кэм
│   ├── Dockerfile
│   ├── pom.xml
│   └── src/
│       ├── SandboxController.java  # /execute, /validate, /health
│       ├── LuaExecutor.java        # LuaJ + sandbox ограничения
│       └── WfEnvironment.java      # эмуляция wf.vars, _utils.array
├── tests/                          # Кэм
│   ├── test_e2e.py                 # прогон публичной выборки через API
│   ├── test_sandbox.py             # тесты sandbox отдельно
│   └── public_samples.json         # 8 задач из выборки в JSON
├── docs/
│   ├── architecture-c4.md          # C4-диаграмма
│   └── localscript-openapi.yaml    # копия спеки
└── demo/
    └── demo-video.mp4              # Маша
```

---

## 9. Критичные договорённости

1. **Формат ответа наружу — только `{ "code": "..." }`.** Никаких лишних полей. Жюри ожидает ровно это.

2. **Sandbox эмулирует LowCode-окружение.** Без `wf.vars` и `_utils.array` — валидация бессмысленна. Это самая важная часть sandbox.

3. **`num_predict=256` — жёсткий потолок.** Длинный код (как ISO→Unix, ~50 строк) может не влезть за одну генерацию. Стратегия: если код обрезался — делаем ещё один вызов с "continue this code" (но это рискованно). Альтернатива: для длинных задач использовать шаблоны.

4. **Few-shot примеры из публичной выборки — в system prompt.** Это легальный RAG без внешних сервисов. 2-3 коротких примера дают модели понимание домена.

5. **`error.message` из sandbox — одна строка.** Экономим контекст при retry.

6. **Максимум 3 итерации fix.** После — возвращаем лучший вариант.

---

## 10. Четыре однодневных спринта

### Спринт 1 — Фундамент (день 1)

**Цель:** каждый сервис стартует и отвечает на health-check.

| Кто            | Задача                                                     | Definition of Done                              |
|----------------|------------------------------------------------------------|-------------------------------------------------|
| **Никита**       | Выбрать и протестировать модель на GPU, замерить VRAM       | `nvidia-smi` ≤ 8GB при num_ctx=4096             |
| **Никита**       | FastAPI скелет: `POST /generate` → заглушка `{ "code": "return 1" }` | `curl` возвращает 200                           |
| **Богдан+Коля**| Java-проект, `/health` эндпоинт, базовый LuaJ executor     | `curl /health` → 200, `curl /execute` с простым кодом работает |
| **Богдан+Коля**| Эмуляция `wf.vars` — прокинуть JSON-контекст в Lua globals  | `return wf.vars.x` с `{"wf":{"vars":{"x":42}}}` → `42` |
| **Кэм**        | Скелет тестов: `public_samples.json` из 8 задач выборки     | JSON-файл с полями `prompt`, `expected_code`, `context` |
| **Кэм**        | Тест sandbox: прогнать 3 простых задачи через `/execute`    | 3/3 зелёные                                     |
| **Маша**       | docker-compose с 3 сервисами + ollama + model-init          | `docker-compose up` поднимает всё, модель скачивается |
| **Маша**       | README: инструкция запуска                                   | Однострочный запуск работает на чистой машине    |

**Блокеры:** нет, все работают параллельно.

---

### Спринт 2 — Agent Loop + Sandbox (день 2)

**Цель:** E2E работает — prompt входит, код выходит.

| Кто            | Задача                                                     | Definition of Done                              |
|----------------|------------------------------------------------------------|-------------------------------------------------|
| **Никита**       | Agent loop: prompt → Ollama → парсинг кода → ответ         | Простой запрос возвращает валидный Lua            |
| **Никита**       | System prompt с domain knowledge + 3 few-shot примера       | Модель генерирует `wf.vars.*` а не `local x =`  |
| **Никита**       | Парсер ответа LLM (` ```lua `, raw text fallback)           | Код корректно извлекается из разных форматов     |
| **Богдан+Коля**| `_utils.array.new()` и `markAsArray()` в sandbox            | Задача 6 (фильтрация) проходит через sandbox     |
| **Богдан+Коля**| `wf.initVariables` поддержка                                | Задача 8 (конвертация времени) принимает контекст|
| **Кэм**        | Интеграционный тест: `curl POST /generate` → проверка       | E2E на 2 простых задачах                         |
| **Кэм**        | Помочь sandbox: sandbox_violation для `os`, `io`, `debug`   | Попытка `os.execute` → ошибка sandbox_violation  |
| **Маша**       | Проверить docker-compose E2E на чистой машине                | Клонировал, `docker-compose up`, curl → код      |

**Блокеры:** Никита ждёт sandbox для цикла валидации (но может работать без него, используя только синтаксическую проверку через `luacheck` локально).

---

### Спринт 3 — Итерации + качество (день 3)

**Цель:** agent умеет чинить свой код, проходит 6/8 публичных задач.

| Кто            | Задача                                                     | Definition of Done                              |
|----------------|------------------------------------------------------------|-------------------------------------------------|
| **Никита**       | Retry loop: ошибка sandbox → промпт "Fix" → повторная генерация | При syntax error — автоматически чинит за 1-2 retry |
| **Никита**       | Оптимизация промптов: прогнать все 8 задач, тюнить          | ≥6/8 задач генерируют работоспособный код        |
| **Никита**       | Обработка обрезанного кода (num_predict=256)                 | Длинные задачи (ISO→Unix) не обрезаются          |
| **Богдан+Коля**| Timeout enforcement (5 сек), graceful kill                   | Бесконечный цикл возвращает `timeout` за 5 сек  |
| **Кэм**        | Полный прогон 8 публичных задач через API, отчёт             | Таблица: задача / pass-fail / кол-во итераций    |
| **Кэм**        | Edge cases: пустой prompt, огромный prompt, невалидный JSON  | Все возвращают адекватный ответ, не 500           |
| **Маша**       | Начать C4-диаграмму и презентацию                            | Черновик 5-7 слайдов                             |

**Блокеры:** Никита зависит от sandbox для retry loop.

---

### Спринт 4 — Полировка + сдача (день 4)

**Цель:** всё стабильно, документация готова, видео записано.

| Кто            | Задача                                                     | Definition of Done                              |
|----------------|------------------------------------------------------------|-------------------------------------------------|
| **Никита**       | Финальная оптимизация промптов по результатам тестов Кэма   | Максимум задач проходят                          |
| **Никита**       | Добавить RAG/шаблоны для типовых паттернов если нужно       | Качество не падает, может расти                  |
| **Богдан+Коля**| Финальные фиксы sandbox по багам из тестов                   | Все 8 задач проходят sandbox без ложных ошибок   |
| **Кэм**        | Финальный E2E прогон, smoke test после `docker-compose up`  | Зелёный прогон на чистом окружении               |
| **Кэм**        | Нагрузочный тест: 8 задач подряд, проверить стабильность    | Ни одного 500, ни одного зависания               |
| **Маша**       | Записать демо-видео (2-3 мин)                                | Видео показывает запуск + 2-3 задачи             |
| **Маша**       | Финализировать презентацию, C4, README                       | Все артефакты готовы к сдаче                      |
| **Все**        | Code freeze, проверка чеклиста сдачи                         | Репо, C4, видео, презентация — всё загружено      |

---

## 11. Чеклист сдачи

- [ ] Репозиторий открыт, README с однострочным запуском
- [ ] `docker-compose up --build` поднимает всё с нуля
- [ ] `POST /generate` отвечает по OpenAPI спеке
- [ ] Модель: `ollama pull <tag>` указан в README
- [ ] VRAM ≤ 8 GB (скриншот nvidia-smi в docs/)
- [ ] C4-диаграмма в `docs/`
- [ ] Демо-видео в `demo/`
- [ ] Презентация загружена