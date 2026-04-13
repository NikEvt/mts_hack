-- @source: patterns
-- @framework: utils_array
-- @tags: filter, map, reduce, find, pluck, group, dedupe, flatten, array

-- filter: оставить элементы по условию
local function filter(arr, predicate)
    local result = _utils.array.new()
    for _, v in ipairs(arr) do
        if predicate(v) then table.insert(result, v) end
    end
    return result
end

-- map: преобразовать каждый элемент
local function map(arr, transform)
    local result = _utils.array.new()
    for _, v in ipairs(arr) do
        table.insert(result, transform(v))
    end
    return result
end

-- reduce: свернуть массив в одно значение
local function reduce(arr, fn, init)
    local acc = init
    for _, v in ipairs(arr) do acc = fn(acc, v) end
    return acc
end

-- find: первый элемент по условию (или nil)
local function find(arr, predicate)
    for _, v in ipairs(arr) do
        if predicate(v) then return v end
    end
    return nil
end

-- find_index: индекс первого подходящего элемента (или nil)
local function find_index(arr, predicate)
    for i, v in ipairs(arr) do
        if predicate(v) then return i end
    end
    return nil
end

-- any: есть ли хоть один подходящий
local function any(arr, predicate)
    for _, v in ipairs(arr) do
        if predicate(v) then return true end
    end
    return false
end

-- all: все ли подходят
local function all(arr, predicate)
    for _, v in ipairs(arr) do
        if not predicate(v) then return false end
    end
    return true
end

-- count: сколько элементов удовлетворяют условию
local function count_if(arr, predicate)
    local n = 0
    for _, v in ipairs(arr) do
        if predicate(v) then n = n + 1 end
    end
    return n
end

-- pluck: извлечь поле из каждого объекта
local function pluck(arr, field)
    local result = _utils.array.new()
    for _, item in ipairs(arr) do
        table.insert(result, item[field])
    end
    return result
end

-- ensureArray: гарантировать что значение — массив
local function ensureArray(t)
    if type(t) ~= "table" then return {t} end
    local isArray = true
    for k in pairs(t) do
        if type(k) ~= "number" or math.floor(k) ~= k then
            isArray = false; break
        end
    end
    return isArray and t or {t}
end

-- dedupe: убрать дубликаты (порядок первого вхождения)
local function dedupe(arr)
    local seen = {}
    local result = _utils.array.new()
    for _, v in ipairs(arr) do
        local key = tostring(v)
        if not seen[key] then
            seen[key] = true
            table.insert(result, v)
        end
    end
    return result
end

-- dedupe_by: убрать дубликаты по ключу объекта
local function dedupe_by(arr, field)
    local seen = {}
    local result = _utils.array.new()
    for _, item in ipairs(arr) do
        local key = tostring(item[field])
        if not seen[key] then
            seen[key] = true
            table.insert(result, item)
        end
    end
    return result
end

-- group_by: словарь {key → [элементы]}
local function group_by(arr, field)
    local groups = {}
    for _, item in ipairs(arr) do
        local key = tostring(item[field])
        if groups[key] == nil then groups[key] = _utils.array.new() end
        table.insert(groups[key], item)
    end
    return groups
end

-- group_by_fn: группировка по функции
local function group_by_fn(arr, key_fn)
    local groups = {}
    for _, v in ipairs(arr) do
        local key = tostring(key_fn(v))
        if groups[key] == nil then groups[key] = _utils.array.new() end
        table.insert(groups[key], v)
    end
    return groups
end

-- slice: подмассив [from..to] (1-based включительно)
local function slice(arr, from, to)
    local result = _utils.array.new()
    for i = from, math.min(to or #arr, #arr) do
        table.insert(result, arr[i])
    end
    return result
end

-- flatten: раскрыть один уровень вложенности
local function flatten(arr)
    local result = _utils.array.new()
    for _, v in ipairs(arr) do
        if type(v) == "table" then
            for _, inner in ipairs(v) do table.insert(result, inner) end
        else
            table.insert(result, v)
        end
    end
    return result
end

-- reverse: массив в обратном порядке
local function reverse(arr)
    local result = _utils.array.new()
    for i = #arr, 1, -1 do
        table.insert(result, arr[i])
    end
    return result
end

-- zip: объединить два массива попарно в массив пар
local function zip(a, b)
    local result = _utils.array.new()
    for i = 1, math.min(#a, #b) do
        table.insert(result, {a[i], b[i]})
    end
    return result
end

-- sum: сумма числовых элементов
local function sum(arr)
    local s = 0
    for _, v in ipairs(arr) do s = s + (tonumber(v) or 0) end
    return s
end

-- max_by: объект с максимальным числовым полем
local function max_by(arr, field)
    local best, best_val = nil, -math.huge
    for _, item in ipairs(arr) do
        local val = tonumber(item[field]) or -math.huge
        if val > best_val then best_val = val; best = item end
    end
    return best
end

-- min_by: объект с минимальным числовым полем
local function min_by(arr, field)
    local best, best_val = nil, math.huge
    for _, item in ipairs(arr) do
        local val = tonumber(item[field]) or math.huge
        if val < best_val then best_val = val; best = item end
    end
    return best
end

-- contains: есть ли значение в массиве
local function contains(arr, target)
    for _, v in ipairs(arr) do
        if v == target then return true end
    end
    return false
end

-- index_of: индекс значения в массиве (или nil)
local function index_of(arr, target)
    for i, v in ipairs(arr) do
        if v == target then return i end
    end
    return nil
end

-- take: первые N элементов
local function take(arr, n)
    return slice(arr, 1, n)
end

-- drop: массив без первых N элементов
local function drop(arr, n)
    return slice(arr, n + 1, #arr)
end

-- chunk: разбить на подмассивы по N элементов
local function chunk(arr, n)
    local result = _utils.array.new()
    local i = 1
    while i <= #arr do
        local part = _utils.array.new()
        for j = i, math.min(i + n - 1, #arr) do
            table.insert(part, arr[j])
        end
        table.insert(result, part)
        i = i + n
    end
    return result
end

-- count_values: {значение → количество вхождений}
local function count_values(arr)
    local counts = {}
    for _, v in ipairs(arr) do
        local k = tostring(v)
        counts[k] = (counts[k] or 0) + 1
    end
    return counts
end
