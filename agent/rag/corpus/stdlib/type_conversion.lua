-- @source: stdlib
-- @framework: type_conversion
-- @tags: tonumber, tostring, type, pcall, error, coerce

-- tonumber: безопасное преобразование к числу
local function to_num(v)
    return tonumber(v)            -- nil если не конвертируется
end

local function to_num_or_default(v, default)
    return tonumber(v) or default
end

-- tostring: явная конвертация в строку
local function to_str(v)
    return tostring(v)
end

-- type: определить тип значения
local function type_of(v)
    return type(v)   -- "nil","boolean","number","string","table","function"
end

local function is_string(v)
    return type(v) == "string"
end

local function is_number(v)
    return type(v) == "number"
end

local function is_table(v)
    return type(v) == "table"
end

local function is_nil(v)
    return v == nil
end

-- Безопасное чтение поля с дефолтом
local function get_field(obj, field, default)
    if type(obj) ~= "table" then return default end
    local v = obj[field]
    if v == nil then return default end
    return v
end

-- Безопасное вложенное чтение
local function deep_get(obj, ...)
    local cur = obj
    for _, key in ipairs({...}) do
        if type(cur) ~= "table" then return nil end
        cur = cur[key]
    end
    return cur
end

-- pcall: безопасный вызов — не бросает ошибку наружу
local function safe_call(fn, ...)
    local ok, result = pcall(fn, ...)
    if ok then return result end
    return nil  -- result содержал бы сообщение ошибки
end

-- pcall: вернуть (значение, ошибку) как пару
local function try(fn, ...)
    local ok, result = pcall(fn, ...)
    if ok then return result, nil end
    return nil, result
end

-- error: явный выброс ошибки
local function assert_not_nil(v, msg)
    if v == nil then error(msg or "unexpected nil") end
    return v
end

-- Нормализовать булево из разных форматов
local function to_bool(v)
    if type(v) == "boolean" then return v end
    if v == "true" or v == "1" or v == 1 then return true end
    if v == "false" or v == "0" or v == 0 then return false end
    return v ~= nil
end

-- Конвертировать строку "123.45" или число → float
local function parse_number(v)
    if type(v) == "number" then return v end
    local s = tostring(v):gsub(",", ".")   -- локали с запятой
    return tonumber(s)
end
