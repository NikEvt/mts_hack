-- @source: platform
-- @framework: wf_vars
-- @tags: api, reference, wf, wf.vars, wf.initVariables, _utils, array, signature

-- ═══════════════════════════════════════════════════════════════════════════
--  Справочник API платформы LowCode (точные сигнатуры и правила использования)
-- ═══════════════════════════════════════════════════════════════════════════

-- ── wf.vars ────────────────────────────────────────────────────────────────
--
--  wf.vars — таблица переменных текущего воркфлоу.
--  Объявлены в конструкторе LowCode; доступны на чтение и запись.
--
--  Соглашение об именовании переменных:
--    <name>_s   строка    (string)
--    <name>_n   число     (number)
--    <name>_b   булево    (boolean)
--    <name>_d   дата      (string ISO 8601)
--    <name>     объект или массив (без суффикса)
--
--  Примеры доступа:
local name    = wf.vars.customer_name_s        -- строка
local amount  = tonumber(wf.vars.amount_n)     -- число (всегда через tonumber)
local items   = wf.vars.order_items            -- массив/объект
local is_vip  = wf.vars.is_vip_b               -- boolean

--  Запись в переменную:
wf.vars.result_n = 42
wf.vars.status_s = "done"

-- ── wf.initVariables ───────────────────────────────────────────────────────
--
--  wf.initVariables(defaults)
--    Инициализирует переменные значениями по умолчанию,
--    только если они ещё не установлены (не перезаписывает существующие).
--    defaults — таблица {имя_переменной = значение_по_умолчанию}
--    Возвращает: nil
--
wf.initVariables({
    counter_n  = 0,
    status_s   = "pending",
    is_active_b = false,
})
-- После вызова wf.vars.counter_n == 0, если не был задан ранее

-- ── _utils.array.new() ─────────────────────────────────────────────────────
--
--  _utils.array.new() → table
--    Создаёт пустую таблицу, помеченную как массив для JSON-сериализации.
--    Обязательно использовать вместо {} когда нужен пустой массив в результате.
--    Если использовать {}, платформа может сериализовать пустую таблицу
--    как объект {} вместо массива [].
--
local result = _utils.array.new()           -- правильно для нового массива
table.insert(result, "first_item")
table.insert(result, "second_item")
return result                               -- вернёт ["first_item","second_item"]

-- ── _utils.array.markAsArray() ─────────────────────────────────────────────
--
--  _utils.array.markAsArray(t) → nil
--    Помечает существующую таблицу как массив для сериализации.
--    Используется когда массив создан через {} или получен из wf.vars.
--
local arr = {1, 2, 3}
_utils.array.markAsArray(arr)               -- теперь сериализуется как [1,2,3]

-- ── Типичные паттерны ──────────────────────────────────────────────────────

-- Фильтрация в новый массив:
local filtered = _utils.array.new()
for _, item in ipairs(wf.vars.items) do
    if item.active then
        table.insert(filtered, item)
    end
end
return filtered

-- Трансформация массива:
local mapped = _utils.array.new()
for _, item in ipairs(wf.vars.items) do
    table.insert(mapped, item.name)
end
return mapped

-- Безопасное чтение числового поля:
local count = tonumber(wf.vars.count_n) or 0

-- Безопасное чтение строкового поля:
local label = tostring(wf.vars.label_s or "")
