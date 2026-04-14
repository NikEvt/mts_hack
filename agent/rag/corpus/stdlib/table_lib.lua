-- @source: stdlib
-- @framework: table
-- @tags: table, insert, remove, concat, sort, pairs, ipairs

-- table.insert: добавить в конец
local function append(arr, val)
    table.insert(arr, val)
    return arr
end

-- table.insert: вставить по индексу
local function insert_at(arr, idx, val)
    table.insert(arr, idx, val)
    return arr
end

-- table.remove: удалить последний элемент
local function pop(arr)
    return table.remove(arr)
end

-- table.remove: удалить по индексу
local function remove_at(arr, idx)
    return table.remove(arr, idx)
end

-- table.concat: собрать строки через разделитель
local function join(arr, sep)
    return table.concat(arr, sep)     -- {"a","b","c"}, ", " → "a, b, c"
end

-- table.sort: по возрастанию (числа)
local function sort_asc(arr)
    local copy = _utils.array.new()
    for _, v in ipairs(arr) do table.insert(copy, v) end
    table.sort(copy)
    return copy
end

-- table.sort: по убыванию
local function sort_desc(arr)
    local copy = _utils.array.new()
    for _, v in ipairs(arr) do table.insert(copy, v) end
    table.sort(copy, function(a, b) return a > b end)
    return copy
end

-- table.sort: по числовому полю объекта
local function sort_by_field(arr, field)
    local copy = _utils.array.new()
    for _, v in ipairs(arr) do table.insert(copy, v) end
    table.sort(copy, function(a, b)
        return (tonumber(a[field]) or 0) < (tonumber(b[field]) or 0)
    end)
    return copy
end

-- table.sort: по строковому полю
local function sort_by_string_field(arr, field)
    local copy = _utils.array.new()
    for _, v in ipairs(arr) do table.insert(copy, v) end
    table.sort(copy, function(a, b)
        return tostring(a[field]) < tostring(b[field])
    end)
    return copy
end

-- ipairs: обход числовых ключей по порядку (до первого nil)
local function sum_array(arr)
    local s = 0
    for _, v in ipairs(arr) do s = s + v end
    return s
end

-- pairs: обход всех ключей (строковые + числовые)
local function keys(t)
    local result = _utils.array.new()
    for k in pairs(t) do
        table.insert(result, k)
    end
    return result
end

local function values_list(t)
    local result = _utils.array.new()
    for _, v in pairs(t) do
        table.insert(result, v)
    end
    return result
end

-- Длина массива (только числовые ключи)
local function array_len(arr)
    return #arr
end

-- Копирование массива (shallow)
local function shallow_copy(arr)
    local result = _utils.array.new()
    for _, v in ipairs(arr) do table.insert(result, v) end
    return result
end

-- Копирование словаря (shallow)
local function dict_copy(t)
    local result = {}
    for k, v in pairs(t) do result[k] = v end
    return result
end

-- Слияние двух словарей (второй перезаписывает первый)
local function merge_dicts(base, override)
    local result = {}
    for k, v in pairs(base) do result[k] = v end
    for k, v in pairs(override) do result[k] = v end
    return result
end

-- Проверить, что таблица — массив (все ключи числовые последовательные)
local function is_array(t)
    if type(t) ~= "table" then return false end
    local count = 0
    for k in pairs(t) do
        count = count + 1
        if type(k) ~= "number" or math.floor(k) ~= k or k < 1 then
            return false
        end
    end
    return count == #t
end

-- ensureArray: гарантировать что значение — массив
local function ensure_array(t)
    if type(t) ~= "table" then return {t} end
    if is_array(t) then return t end
    return {t}
end

-- Flatten: раскрыть один уровень вложенности
local function flatten(arr)
    local result = _utils.array.new()
    for _, v in ipairs(arr) do
        if type(v) == "table" then
            for _, inner in ipairs(v) do
                table.insert(result, inner)
            end
        else
            table.insert(result, v)
        end
    end
    return result
end

-- Zip: объединить два массива попарно
local function zip(a, b)
    local result = _utils.array.new()
    local len = math.min(#a, #b)
    for i = 1, len do
        table.insert(result, {a[i], b[i]})
    end
    return result
end

-- Reduce: свернуть массив
local function reduce(arr, fn, init)
    local acc = init
    for _, v in ipairs(arr) do
        acc = fn(acc, v)
    end
    return acc
end
