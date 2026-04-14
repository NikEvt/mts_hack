-- @source: stdlib
-- @framework: string
-- @tags: string, format, find, match, gmatch, sub

-- string.format: форматирование по шаблону (аналог printf)
local function fmt_float(n)
    return string.format("%.2f", n)          -- "3.14"
end

local function fmt_padded_int(n)
    return string.format("%05d", n)          -- "00042"
end

local function fmt_path(a, b)
    return string.format("%s/%s", a, b)      -- "foo/bar"
end

-- string.find: поиск подстроки → (start, end) или nil
local function find_pos(str, sub)
    local s, e = string.find(str, sub)       -- 7, 11 для "hello world"/"world"
    return s, e
end

-- string.match: захват групп по паттерну
local function parse_date_parts(date_str)
    -- "2023-10-15" → "2023", "10", "15"
    local y, m, d = string.match(date_str, "(%d+)-(%d+)-(%d+)")
    return y, m, d
end

local function match_first_word(s)
    return string.match(s, "(%a+)")
end

-- string.gmatch: итерация по всем совпадениям
local function split_words(str)
    local words = _utils.array.new()
    for w in string.gmatch(str, "%S+") do
        table.insert(words, w)
    end
    return words
end

local function split_by_comma(str)
    local parts = _utils.array.new()
    for part in string.gmatch(str, "([^,]+)") do
        table.insert(parts, part)
    end
    return parts
end

-- string.sub: подстрока по индексам (1-based, отрицательные — от конца)
local function first_n(str, n)
    return string.sub(str, 1, n)
end

local function last_n(str, n)
    return string.sub(str, -n)
end

local function safe_sub(str, s, e)
    local r = string.sub(str, s, math.min(e, #str))
    return r ~= "" and r or "00"
end

-- string.len / # оператор
local function str_length(str)
    return string.len(str)   -- или просто #str
end

-- string.upper / string.lower
local function normalize_key(s)
    return string.lower(s)
end

local function to_upper(s)
    return string.upper(s)
end

-- string.rep: повторение строки
local function repeat_str(s, n)
    return string.rep(s, n)    -- string.rep("-", 10) → "----------"
end

-- string.byte / string.char: символ ↔ ASCII код
local function char_code(c)
    return string.byte(c)      -- "A" → 65
end

local function code_char(n)
    return string.char(n)      -- 65 → "A"
end

-- string.reverse: перевернуть строку
local function rev(s)
    return string.reverse(s)
end

-- string.gsub: замена по паттерну (возвращает строку и кол-во замен)
local function remove_spaces(s)
    return (string.gsub(s, "%s+", ""))
end

local function replace_all(str, from, to)
    return (string.gsub(str, from, to))
end

-- Trim: убрать пробелы по краям
local function trim(s)
    return s:match("^%s*(.-)%s*$")
end

-- Проверка: строка начинается с префикса
local function starts_with(str, prefix)
    return string.sub(str, 1, #prefix) == prefix
end

-- Проверка: строка заканчивается на суффикс
local function ends_with(str, suffix)
    return string.sub(str, -#suffix) == suffix
end

-- Разбить ISO 8601 на части
local function split_iso_datetime(iso)
    -- "2023-10-15T14:30:00" → date="2023-10-15", time="14:30:00"
    local date, time = string.match(iso, "(.+)T(.+)")
    return date, time
end
