-- @source: patterns
-- @framework: general
-- @tags: error, pcall, nil, validation, guard, safe, type_check, assert

-- ── Безопасный доступ к полям ───────────────────────────────────────────────

-- безопасное чтение поля (возвращает default вместо nil)
local function safe_get(t, key, default)
    if type(t) ~= "table" then return default end
    local v = t[key]
    return v ~= nil and v or default
end

-- безопасное чтение вложенного поля a.b.c без ошибки если промежуточный nil
local function deep_get(t, ...)
    local cur = t
    for _, key in ipairs({...}) do
        if type(cur) ~= "table" then return nil end
        cur = cur[key]
    end
    return cur
end

-- ── Безопасные преобразования типов ────────────────────────────────────────

-- безопасный tonumber: возвращает default при ошибке
local function to_number_safe(v, default)
    local n = tonumber(v)
    return n ~= nil and n or (default or 0)
end

-- безопасный tostring: nil → ""
local function to_string_safe(v)
    if v == nil then return "" end
    return tostring(v)
end

-- ── Guard-условия ──────────────────────────────────────────────────────────

-- guard для рекурсии: бросает ошибку при превышении глубины
local function check_depth(depth, max_depth)
    if depth > (max_depth or 100) then
        error(string.format("max recursion depth %d exceeded", max_depth))
    end
end

-- guard для индекса массива (1-based)
local function check_index(arr, i)
    if i < 1 or i > #arr then
        error(string.format("index %d out of bounds [1..%d]", i, #arr))
    end
end

-- ── Проверки типов ─────────────────────────────────────────────────────────

-- assert_type: бросает понятную ошибку если тип не совпадает
local function assert_type(v, expected, name)
    if type(v) ~= expected then
        error(string.format("%s: expected %s, got %s", name or "value", expected, type(v)))
    end
    return v
end

local function assert_string(v, name)  return assert_type(v, "string", name)  end
local function assert_number(v, name)  return assert_type(v, "number", name)  end
local function assert_table(v, name)   return assert_type(v, "table",  name)  end

-- ── Защищённый вызов (pcall) ───────────────────────────────────────────────

-- безопасный вызов функции: возвращает (ok, result_or_error)
local function try(fn, ...)
    local ok, result = pcall(fn, ...)
    return ok, result
end

-- выполнить fn, при ошибке вернуть fallback
local function try_or(fn, fallback, ...)
    local ok, result = pcall(fn, ...)
    return ok and result or fallback
end

-- ── Проверка непустоты ─────────────────────────────────────────────────────

-- вернуть true если значение считается "пустым"
local function is_empty(v)
    if v == nil then return true end
    if v == "" then return true end
    if type(v) == "table" and next(v) == nil then return true end
    return false
end

-- вернуть значение или ошибку если пустое
local function require_value(v, name)
    if is_empty(v) then
        error(string.format("%s is required but was empty or nil", name or "value"))
    end
    return v
end
