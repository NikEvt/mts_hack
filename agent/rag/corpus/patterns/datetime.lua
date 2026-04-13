-- @source: patterns
-- @framework: datetime
-- @tags: datetime, iso8601, unix_timestamp, parse, format

-- Разбить ISO 8601 "YYYY-MM-DDTHH:MM:SS[.fff][Z]" на компоненты
local function parse_iso8601(iso_str)
    local y, mo, d, h, mi, s =
        iso_str:match("(%d+)-(%d+)-(%d+)T(%d+):(%d+):(%d+)")
    return tonumber(y), tonumber(mo), tonumber(d),
           tonumber(h), tonumber(mi), tonumber(s)
end

-- Извлечь только дату из ISO 8601
local function iso_to_date(iso_str)
    return iso_str:match("^(%d%d%d%d%-%d%d%-%d%d)")
end

-- Извлечь только время
local function iso_to_time(iso_str)
    return iso_str:match("T(%d%d:%d%d:%d%d)")
end

-- safe_sub: подстрока с защитой от выхода за границу
local function safe_sub(str, s, e)
    local r = string.sub(str, s, math.min(e, #str))
    return r ~= "" and r or "00"
end

-- Компактные строки YYYYMMDD + HHMMSS → ISO 8601 с суффиксом .000Z
local function compact_to_iso(datum, time_str)
    datum    = tostring(datum)
    time_str = tostring(time_str)
    return string.format("%s-%s-%sT%s:%s:%s.000Z",
        safe_sub(datum, 1, 4),
        safe_sub(datum, 5, 6),
        safe_sub(datum, 7, 8),
        safe_sub(time_str, 1, 2),
        safe_sub(time_str, 3, 4),
        safe_sub(time_str, 5, 6))
end

-- Компактная дата YYYYMMDD → "YYYY-MM-DD"
local function compact_date_to_iso(datum)
    datum = tostring(datum)
    return string.format("%s-%s-%s",
        safe_sub(datum, 1, 4),
        safe_sub(datum, 5, 6),
        safe_sub(datum, 7, 8))
end

-- Компактное время HHMMSS → "HH:MM:SS"
local function compact_time_to_iso(time_str)
    time_str = tostring(time_str)
    return string.format("%s:%s:%s",
        safe_sub(time_str, 1, 2),
        safe_sub(time_str, 3, 4),
        safe_sub(time_str, 5, 6))
end

-- Проверка високосного года
local function is_leap(year)
    return (year % 4 == 0 and year % 100 ~= 0) or (year % 400 == 0)
end

-- Количество дней в месяце
local _mdays = {31,28,31,30,31,30,31,31,30,31,30,31}
local function days_in_month(year, month)
    if month == 2 and is_leap(year) then return 29 end
    return _mdays[month]
end

-- Дней от Unix epoch (1970-01-01) до начала даты
local function days_since_epoch(year, month, day)
    local days = 0
    for y = 1970, year - 1 do
        days = days + (is_leap(y) and 366 or 365)
    end
    for m = 1, month - 1 do
        days = days + _mdays[m]
        if m == 2 and is_leap(year) then days = days + 1 end
    end
    return days + day - 1
end

-- ISO 8601 → Unix timestamp (секунды)
local function iso_to_unix(iso_str)
    local y, mo, d, h, mi, s = parse_iso8601(iso_str)
    if not y then return nil end
    local total_days = days_since_epoch(y, mo, d)
    return total_days * 86400 + h * 3600 + mi * 60 + s
end

-- Unix timestamp → компоненты даты (year, month, day, hour, min, sec)
local function unix_to_date_parts(ts)
    ts = math.floor(ts)
    local sec  = ts % 60;  ts = math.floor(ts / 60)
    local min  = ts % 60;  ts = math.floor(ts / 60)
    local hour = ts % 24;  ts = math.floor(ts / 24)
    -- ts теперь — количество дней с эпохи
    local year = 1970
    while true do
        local yd = is_leap(year) and 366 or 365
        if ts < yd then break end
        ts = ts - yd
        year = year + 1
    end
    local month = 1
    while true do
        local md = days_in_month(year, month)
        if ts < md then break end
        ts = ts - md
        month = month + 1
    end
    return year, month, ts + 1, hour, min, sec
end

-- Unix timestamp → ISO 8601
local function unix_to_iso(ts)
    local y, mo, d, h, mi, s = unix_to_date_parts(ts)
    return string.format("%04d-%02d-%02dT%02d:%02d:%02d.000Z",
        y, mo, d, h, mi, s)
end

-- Разница двух ISO 8601 дат в секундах (a - b)
local function iso_diff_seconds(iso_a, iso_b)
    return iso_to_unix(iso_a) - iso_to_unix(iso_b)
end

-- Добавить секунды к ISO 8601 строке
local function iso_add_seconds(iso_str, seconds)
    return unix_to_iso(iso_to_unix(iso_str) + seconds)
end

-- Форматировать unix ts → "YYYY-MM-DD"
local function unix_to_date_str(ts)
    local y, mo, d = unix_to_date_parts(ts)
    return string.format("%04d-%02d-%02d", y, mo, d)
end

-- Получить день недели (0=воскресенье ... 6=суббота)
local function day_of_week(year, month, day)
    -- Алгоритм Целлера (упрощённый)
    local days = days_since_epoch(year, month, day)
    return (days + 4) % 7   -- 1970-01-01 = четверг = 4
end

-- ISO 8601 с timezone-offset (+HH:MM / -HH:MM) → Unix timestamp (секунды)
-- Поддерживает: "2023-10-15T15:30:00+03:00", "...Z" (через iso_to_unix), "...+00:00"
local function iso_to_unix_tz(iso_str)
    -- Попытка с миллисекундами: ...T...:...:....fff+HH:MM
    local y, mo, d, h, mi, s, sign, oh, om =
        iso_str:match("(%d+)-(%d+)-(%d+)T(%d+):(%d+):(%d+)%.%d+([+-])(%d+):(%d+)")
    -- Без миллисекунд: ...T...:...:...+HH:MM
    if not y then
        y, mo, d, h, mi, s, sign, oh, om =
            iso_str:match("(%d+)-(%d+)-(%d+)T(%d+):(%d+):(%d+)([+-])(%d+):(%d+)")
    end
    -- Суффикс Z или без timezone — делегируем в iso_to_unix
    if not y then return iso_to_unix(iso_str) end
    local total = days_since_epoch(tonumber(y), tonumber(mo), tonumber(d)) * 86400
        + tonumber(h) * 3600 + tonumber(mi) * 60 + tonumber(s)
    local offset = tonumber(oh) * 3600 + tonumber(om) * 60
    -- "+" означает, что локальное время опережает UTC → вычитаем offset
    return sign == "+" and total - offset or total + offset
end
