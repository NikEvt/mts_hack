-- @source: stdlib
-- @framework: math
-- @tags: math, floor, ceil, abs, max, min, sqrt, pow, round

-- Базовые операции
local function floor_val(n)
    return math.floor(n)          -- math.floor(3.7) → 3
end

local function ceil_val(n)
    return math.ceil(n)           -- math.ceil(3.2) → 4
end

local function abs_val(n)
    return math.abs(n)            -- math.abs(-5) → 5
end

local function max_val(a, b)
    return math.max(a, b)         -- вариант с двумя аргументами
end

local function min_val(a, b)
    return math.min(a, b)
end

local function max_of_array(arr)
    return math.max(table.unpack(arr))
end

local function min_of_array(arr)
    return math.min(table.unpack(arr))
end

local function sqrt_val(n)
    return math.sqrt(n)           -- math.sqrt(16) → 4.0
end

local function pow_val(base, exp)
    return math.pow(base, exp)    -- math.pow(2, 10) → 1024 (LuaJ 5.2)
end

local function fmod_val(a, b)
    return math.fmod(a, b)        -- math.fmod(10, 3) → 1.0
end

-- Округление до N знаков
local function round(n, decimals)
    local factor = math.pow(10, decimals or 0)
    return math.floor(n * factor + 0.5) / factor
end

-- Округление до целого (обычное)
local function round_int(n)
    return math.floor(n + 0.5)
end

-- Зажать число в диапазон [lo, hi]
local function clamp(n, lo, hi)
    return math.max(lo, math.min(hi, n))
end

-- Знак числа: -1, 0, 1
local function sign(n)
    if n > 0 then return 1
    elseif n < 0 then return -1
    else return 0 end
end

-- math.huge: бесконечность — удобно для начального min/max
local function find_min(arr)
    local best = math.huge
    for _, v in ipairs(arr) do
        if tonumber(v) < best then best = tonumber(v) end
    end
    return best
end

local function find_max(arr)
    local best = -math.huge
    for _, v in ipairs(arr) do
        if tonumber(v) > best then best = tonumber(v) end
    end
    return best
end

-- Среднее арифметическое
local function average(arr)
    if #arr == 0 then return 0 end
    local s = 0
    for _, v in ipairs(arr) do s = s + tonumber(v) end
    return s / #arr
end

-- Целочисленное деление (аналог // в Python)
local function int_div(a, b)
    return math.floor(a / b)
end

-- Остаток от деления (всегда положительный)
local function pos_mod(a, b)
    return ((a % b) + b) % b
end

-- Проверка: число целое
local function is_integer(n)
    return math.floor(n) == n
end
