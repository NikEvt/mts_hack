-- @source: patterns
-- @framework: string_patterns
-- @tags: string, split, trim, replace, parse, validate, format

-- split: разбить строку на массив по разделителю (literal)
local function split(str, sep)
    local result = _utils.array.new()
    local pattern = "([^" .. sep .. "]+)"
    for part in string.gmatch(str, pattern) do
        table.insert(result, part)
    end
    return result
end

-- split по пробельным символам
local function split_whitespace(str)
    local result = _utils.array.new()
    for w in string.gmatch(str, "%S+") do
        table.insert(result, w)
    end
    return result
end

-- trim: убрать пробелы по краям
local function trim(s)
    return s:match("^%s*(.-)%s*$")
end

-- ltrim / rtrim
local function ltrim(s)
    return s:match("^%s*(.*)")
end

local function rtrim(s)
    return s:match("(.-)%s*$")
end

-- starts_with / ends_with
local function starts_with(str, prefix)
    return string.sub(str, 1, #prefix) == prefix
end

local function ends_with(str, suffix)
    return string.sub(str, -#suffix) == suffix
end

-- contains: есть ли подстрока
local function contains(str, sub)
    return string.find(str, sub, 1, true) ~= nil
end

-- replace_all: заменить все вхождения (literal, не regex)
local function replace_all(str, from, to)
    -- экранируем спецсимволы паттерна
    local escaped = from:gsub("([%(%)%.%%%+%-%*%?%[%^%$])", "%%%1")
    return (str:gsub(escaped, to))
end

-- count_occurrences: сколько раз подстрока встречается
local function count_occurrences(str, sub)
    local n = 0
    local s = 1
    while true do
        local i = string.find(str, sub, s, true)
        if not i then break end
        n = n + 1
        s = i + #sub
    end
    return n
end

-- pad_left: дополнить строку слева до длины n символом c
local function pad_left(s, n, c)
    c = c or " "
    s = tostring(s)
    while #s < n do s = c .. s end
    return s
end

-- pad_right
local function pad_right(s, n, c)
    c = c or " "
    s = tostring(s)
    while #s < n do s = s .. c end
    return s
end

-- capitalize: первая буква заглавная
local function capitalize(s)
    return string.upper(string.sub(s, 1, 1)) .. string.lower(string.sub(s, 2))
end

-- snake_case → camelCase
local function snake_to_camel(s)
    return s:gsub("_(%a)", function(c) return string.upper(c) end)
end

-- Парсинг "key=value" строки в словарь
local function parse_kv(str, pair_sep, kv_sep)
    pair_sep = pair_sep or "&"
    kv_sep   = kv_sep   or "="
    local result = {}
    for pair in string.gmatch(str, "([^" .. pair_sep .. "]+)") do
        local k, v = string.match(pair, "([^" .. kv_sep .. "]+)" .. kv_sep .. "(.*)")
        if k then result[k] = v end
    end
    return result
end

-- Парсинг CSV-строки (без кавычек)
local function parse_csv_line(line)
    local result = {}
    for field in string.gmatch(line .. ",", "([^,]*),") do
        table.insert(result, field)
    end
    return result
end

-- Проверка строки на число
local function is_numeric(s)
    return tonumber(s) ~= nil
end

-- Проверка email (упрощённая)
local function is_email(s)
    return s:match("^[^@]+@[^@]+%.[^@]+$") ~= nil
end

-- Проверка формата даты YYYY-MM-DD
local function is_iso_date(s)
    if not s:match("^%d%d%d%d%-%d%d%-%d%d$") then return false end
    local y, m, d = s:match("(%d+)-(%d+)-(%d+)")
    m, d = tonumber(m), tonumber(d)
    return m >= 1 and m <= 12 and d >= 1 and d <= 31
end

-- Усечение строки до maxlen с суффиксом "..."
local function truncate(s, maxlen, suffix)
    suffix = suffix or "..."
    if #s <= maxlen then return s end
    return string.sub(s, 1, maxlen - #suffix) .. suffix
end

-- Повторить строку n раз с разделителем
local function repeat_with_sep(s, n, sep)
    local parts = {}
    for _ = 1, n do table.insert(parts, s) end
    return table.concat(parts, sep or "")
end

-- Парсинг JSON-числа из строки (удалить нечисловые символы)
local function extract_number(s)
    local cleaned = s:gsub("[^%d%.%-]", "")
    return tonumber(cleaned)
end
