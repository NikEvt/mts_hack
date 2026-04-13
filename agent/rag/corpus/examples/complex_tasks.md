# Комплексные примеры задач

## Объединить два массива объектов по общему ключу (join)

LEFT JOIN: для каждого элемента из левого найти совпадение в правом по полю id.

```lua
local left  = wf.vars.orders
local right = wf.vars.users

-- Индексируем правый массив для O(1) поиска
local right_index = {}
for _, item in ipairs(right) do
    right_index[tostring(item.id)] = item
end

local result = _utils.array.new()
for _, lo in ipairs(left) do
    local match = right_index[tostring(lo.user_id)]
    local merged = {}
    for k, v in pairs(lo) do merged[k] = v end
    if match then
        for k, v in pairs(match) do
            if merged[k] == nil then merged[k] = v end
        end
    end
    table.insert(result, merged)
end
return result
```

## Посчитать агрегаты по группам

Сумма и количество по полю category.

```lua
local groups = {}
for _, item in ipairs(wf.vars.items) do
    local key = tostring(item.category)
    if groups[key] == nil then
        groups[key] = { count = 0, total = 0 }
    end
    groups[key].count = groups[key].count + 1
    groups[key].total = groups[key].total + (tonumber(item.amount) or 0)
end
return groups
```

## Топ-N объектов по полю

Вернуть 3 объекта с наибольшим score.

```lua
local arr = {}
for _, v in ipairs(wf.vars.items) do table.insert(arr, v) end
table.sort(arr, function(a, b)
    return (tonumber(a.score) or 0) > (tonumber(b.score) or 0)
end)
local result = _utils.array.new()
for i = 1, math.min(3, #arr) do
    table.insert(result, arr[i])
end
return result
```

## Нормализовать массив объектов — заполнить пропущенные поля дефолтами

```lua
local result = _utils.array.new()
for _, item in ipairs(wf.vars.items) do
    table.insert(result, {
        id       = item.id       or "",
        name     = item.name     or "Unknown",
        status   = item.status   or "pending",
        amount   = tonumber(item.amount) or 0,
        priority = tonumber(item.priority) or 1,
    })
end
return result
```

## Разбить длинный массив на страницы и вернуть страницу N

```lua
local arr      = wf.vars.items
local page     = tonumber(wf.vars.page_n)    or 1
local per_page = tonumber(wf.vars.per_page_n) or 10

local from = (page - 1) * per_page + 1
local to   = page * per_page

local result = _utils.array.new()
for i = from, math.min(to, #arr) do
    table.insert(result, arr[i])
end
return result
```

## Преобразовать список объектов в словарь {id → объект}

```lua
local result = {}
for _, item in ipairs(wf.vars.items) do
    result[tostring(item.id)] = item
end
return result
```

## Найти дубликаты в массиве

Вернуть только те значения, которые встречаются больше одного раза.

```lua
local counts = {}
for _, v in ipairs(wf.vars.items) do
    local k = tostring(v)
    counts[k] = (counts[k] or 0) + 1
end
local result = _utils.array.new()
local seen = {}
for _, v in ipairs(wf.vars.items) do
    local k = tostring(v)
    if counts[k] > 1 and not seen[k] then
        seen[k] = true
        table.insert(result, v)
    end
end
return result
```

## Рассчитать разницу между двумя ISO-датами в днях

```lua
local function is_leap(y)
    return (y % 4 == 0 and y % 100 ~= 0) or (y % 400 == 0)
end
local _mdays = {31,28,31,30,31,30,31,31,30,31,30,31}
local function days_since_epoch(y, mo, d)
    local days = 0
    for yr = 1970, y - 1 do days = days + (is_leap(yr) and 366 or 365) end
    for m = 1, mo - 1 do
        days = days + _mdays[m]
        if m == 2 and is_leap(y) then days = days + 1 end
    end
    return days + d - 1
end
local function parse(iso)
    local y, mo, d = iso:match("(%d+)-(%d+)-(%d+)")
    return days_since_epoch(tonumber(y), tonumber(mo), tonumber(d))
end
local d1 = parse(tostring(wf.vars.date_from_s))
local d2 = parse(tostring(wf.vars.date_to_s))
return math.abs(d2 - d1)
```

## Форматировать число как денежную сумму

```lua
local amount = tonumber(wf.vars.amount_n) or 0
local currency = tostring(wf.vars.currency_s or "USD")
return string.format("%s %.2f", currency, amount)
```

## Объединить строки из массива с кастомным форматом

```lua
local items = wf.vars.items
local result = _utils.array.new()
for i, item in ipairs(items) do
    table.insert(result, string.format("%d. %s (%s)",
        i,
        tostring(item.name),
        tostring(item.status)))
end
return table.concat(result, "\n")
```

## Проверить все ли элементы удовлетворяют условию

```lua
local items = wf.vars.items
for _, item in ipairs(items) do
    if not (item.status == "approved") then
        return false
    end
end
return true
```

## Получить уникальные значения поля из массива объектов

```lua
local seen = {}
local result = _utils.array.new()
for _, item in ipairs(wf.vars.items) do
    local val = tostring(item.category)
    if not seen[val] then
        seen[val] = true
        table.insert(result, val)
    end
end
return result
```

## Очистить объект, оставив только указанные ключи

Для каждого объекта в массиве обнулить все поля, кроме разрешённых (whitelist).

```lua
local whitelist = { ID = true, ENTITY_ID = true, CALL = true }
local result = wf.vars.RESTbody.result
for _, entry in pairs(result) do
    for key in pairs(entry) do
        if not whitelist[key] then
            entry[key] = nil
        end
    end
end
return result
```
