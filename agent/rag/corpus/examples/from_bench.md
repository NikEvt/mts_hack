# Примеры из бенчмарка

## Последний элемент массива

Получить последний элемент массива по длине.

```lua
return wf.vars.emails[#wf.vars.emails]
```

## Счётчик попыток

Увеличить числовую переменную на 1.

```lua
return wf.vars.try_count_n + 1
```

## Приведение времени к ISO 8601

Конвертировать компактные строки YYYYMMDD и HHMMSS в формат ISO 8601 с суффиксом .000Z.

```lua
local function safe_sub(str, start, finish)
    local s = string.sub(str, start, math.min(finish, #str))
    return s ~= "" and s or "00"
end
local datum    = tostring(wf.vars.datum_s)
local time_str = tostring(wf.vars.time_s)
return string.format("%s-%s-%sT%s:%s:%s.000Z",
    safe_sub(datum, 1, 4),
    safe_sub(datum, 5, 6),
    safe_sub(datum, 7, 8),
    safe_sub(time_str, 1, 2),
    safe_sub(time_str, 3, 4),
    safe_sub(time_str, 5, 6))
```

## Конкатенация строк через разделитель

Собрать массив строк в одну через запятую с пробелом.

```lua
return table.concat(wf.vars.items, ", ")
```

## Фильтрация nil и пустых строк из массива

Убрать из массива nil-значения и пустые строки.

```lua
local result = _utils.array.new()
for _, v in ipairs(wf.vars.values) do
    if v ~= nil and v ~= "" then
        table.insert(result, v)
    end
end
return result
```

## Сумма числовых элементов массива

Сложить все числа в массиве.

```lua
local sum = 0
for _, v in ipairs(wf.vars.numbers) do
    sum = sum + tonumber(v)
end
return sum
```

## Поиск объекта в массиве по полю

Найти первый объект, у которого поле id совпадает с искомым значением.

```lua
local target = tostring(wf.vars.target_id)
for _, item in ipairs(wf.vars.items) do
    if tostring(item.id) == target then
        return item
    end
end
return nil
```

## Извлечение поля из каждого элемента массива (pluck)

Собрать значения одного поля всех объектов в новый массив.

```lua
local result = _utils.array.new()
for _, item in ipairs(wf.vars.items) do
    table.insert(result, item.name)
end
return result
```

## Unix timestamp из ISO 8601

Вычислить Unix timestamp (секунды от 1970-01-01T00:00:00Z) из строки ISO 8601.

```lua
local function is_leap(y)
    return (y % 4 == 0 and y % 100 ~= 0) or (y % 400 == 0)
end
local _mdays = {31,28,31,30,31,30,31,31,30,31,30,31}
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
local iso = tostring(wf.vars.iso_datetime_s)
local y, mo, d, h, mi, s = iso:match("(%d+)-(%d+)-(%d+)T(%d+):(%d+):(%d+)")
local total_days = days_since_epoch(tonumber(y), tonumber(mo), tonumber(d))
return total_days * 86400 + tonumber(h)*3600 + tonumber(mi)*60 + tonumber(s)
```

## Максимальное значение поля среди объектов

Найти объект с максимальным числовым полем score.

```lua
local best = nil
local best_score = -math.huge
for _, item in ipairs(wf.vars.items) do
    local score = tonumber(item.score) or -math.huge
    if score > best_score then
        best_score = score
        best = item
    end
end
return best
```

## Группировка массива по полю

Разбить массив объектов на словарь: ключ — значение поля, значение — массив объектов.

```lua
local groups = {}
for _, item in ipairs(wf.vars.items) do
    local key = tostring(item.category)
    if groups[key] == nil then
        groups[key] = _utils.array.new()
    end
    table.insert(groups[key], item)
end
return groups
```

## Дедупликация массива

Убрать дубликаты, сохранив порядок первого вхождения.

```lua
local seen = {}
local result = _utils.array.new()
for _, v in ipairs(wf.vars.items) do
    local key = tostring(v)
    if not seen[key] then
        seen[key] = true
        table.insert(result, v)
    end
end
return result
```

## Безопасное чтение вложенного поля

Прочитать глубоко вложенное поле без ошибки, если промежуточный объект nil.

```lua
local data = wf.vars.payload
if type(data) ~= "table" then return nil end
local user = data.user
if type(user) ~= "table" then return nil end
return user.email
```

## Подсчёт вхождений значений

Посчитать, сколько раз каждое значение встречается в массиве.

```lua
local counts = {}
for _, v in ipairs(wf.vars.tags) do
    local k = tostring(v)
    counts[k] = (counts[k] or 0) + 1
end
return counts
```

## Срез массива (slice)

Взять подмассив от индекса from до to включительно (1-based).

```lua
local arr   = wf.vars.items
local from  = tonumber(wf.vars.from_n) or 1
local to    = tonumber(wf.vars.to_n)   or #arr
local result = _utils.array.new()
for i = from, math.min(to, #arr) do
    table.insert(result, arr[i])
end
return result
```

## Разбивка строки на массив (split)

Разделить строку по разделителю.

```lua
local str = tostring(wf.vars.input_s)
local sep = tostring(wf.vars.separator_s)
local result = _utils.array.new()
for part in string.gmatch(str, "([^" .. sep .. "]+)") do
    table.insert(result, part)
end
return result
```

## Trim пробелов

Убрать начальные и конечные пробелы из строки.

```lua
local s = tostring(wf.vars.input_s)
return s:match("^%s*(.-)%s*$")
```

## Проверка вхождения значения в массив

Вернуть true, если значение присутствует в массиве.

```lua
local target = wf.vars.target
for _, v in ipairs(wf.vars.items) do
    if v == target then return true end
end
return false
```

## Слияние двух словарей

Объединить два словаря, значения второго перезаписывают первый.

```lua
local result = {}
for k, v in pairs(wf.vars.base) do result[k] = v end
for k, v in pairs(wf.vars.override) do result[k] = v end
return result
```

## Обратный порядок массива

Вернуть массив в обратном порядке.

```lua
local arr    = wf.vars.items
local result = _utils.array.new()
for i = #arr, 1, -1 do
    table.insert(result, arr[i])
end
return result
```

## Сортировка объектов по числовому полю

Отсортировать массив объектов по полю price по возрастанию.

```lua
local arr = {}
for _, v in ipairs(wf.vars.items) do table.insert(arr, v) end
table.sort(arr, function(a, b)
    return (tonumber(a.price) or 0) < (tonumber(b.price) or 0)
end)
return arr
```

## Форматирование числа с фиксированными знаками после запятой

Округлить и отформатировать число до 2 знаков.

```lua
return string.format("%.2f", tonumber(wf.vars.amount_n))
```

## Замена подстроки

Заменить все вхождения подстроки в строке.

```lua
local s      = tostring(wf.vars.input_s)
local from   = tostring(wf.vars.from_s)
local to_str = tostring(wf.vars.to_s)
return (s:gsub(from, to_str))
```

## Рекурсивная функция Фибоначчи с ограничением глубины

Написать рекурсивную функцию fibonacci с ограничением максимальной глубины рекурсии.

```lua
local function fibonacci(n, depth, max_depth)
    depth = depth or 0
    max_depth = max_depth or 12
    if depth >= max_depth then
        error(string.format("max recursion depth %d exceeded", max_depth))
    end
    if n <= 0 then return 0 end
    if n == 1 then return 1 end
    return fibonacci(n - 1, depth + 1, max_depth)
         + fibonacci(n - 2, depth + 1, max_depth)
end

return fibonacci(tonumber(wf.vars.n_n) or 10)
```

## Рекурсивный факториал с ограничением глубины

Вычислить факториал числа рекурсивно, ограничив глубину рекурсии значением max_depth.

```lua
local function factorial(n, depth, max_depth)
    depth = depth or 0
    max_depth = max_depth or 20
    if depth >= max_depth then
        error(string.format("max recursion depth %d exceeded", max_depth))
    end
    if n <= 1 then return 1 end
    return n * factorial(n - 1, depth + 1, max_depth)
end

return factorial(tonumber(wf.vars.n_n) or 5)
```

## Бинарный поиск в отсортированном массиве

Найти индекс элемента в отсортированном массиве. Вернуть nil если не найден.

```lua
local arr    = wf.vars.sorted_items
local target = wf.vars.target
local lo, hi = 1, #arr
while lo <= hi do
    local mid = math.floor((lo + hi) / 2)
    if arr[mid] == target then
        return mid
    elseif arr[mid] < target then
        lo = mid + 1
    else
        hi = mid - 1
    end
end
return nil
```

## Insertion sort массива чисел

Отсортировать массив чисел по возрастанию алгоритмом insertion sort.

```lua
local arr = {}
for _, v in ipairs(wf.vars.numbers) do table.insert(arr, tonumber(v) or 0) end
for i = 2, #arr do
    local key = arr[i]
    local j = i - 1
    while j >= 1 and arr[j] > key do
        arr[j + 1] = arr[j]
        j = j - 1
    end
    arr[j + 1] = key
end
_utils.array.markAsArray(arr)
return arr
```

## Пагинация массива

Вернуть страницу элементов: page начиная с 1, page_size — размер страницы.

```lua
local arr       = wf.vars.items
local page      = tonumber(wf.vars.page_n) or 1
local page_size = tonumber(wf.vars.page_size_n) or 10
local from      = (page - 1) * page_size + 1
local to        = math.min(page * page_size, #arr)
local result    = _utils.array.new()
for i = from, to do
    table.insert(result, arr[i])
end
return result
```

## Дедупликация массива объектов по ключу

Оставить только первое вхождение каждого объекта с уникальным значением поля id.

```lua
local seen   = {}
local result = _utils.array.new()
for _, item in ipairs(wf.vars.items) do
    local key = tostring(item.id)
    if not seen[key] then
        seen[key] = true
        table.insert(result, item)
    end
end
return result
```

## Накопительная сумма с условием (running total)

Посчитать накопительную сумму числового поля amount только для элементов со статусом "paid".

```lua
local total = 0
for _, item in ipairs(wf.vars.items) do
    if item.status == "paid" then
        total = total + (tonumber(item.amount) or 0)
    end
end
return total
```

## Рекурсивное выравнивание вложенного массива

Преобразовать вложенный массив любой глубины в плоский список.

```lua
local function flatten(t, result, depth)
    result = result or _utils.array.new()
    depth  = depth or 0
    if depth > 10 then error("flatten: max depth exceeded") end
    for _, v in ipairs(t) do
        if type(v) == "table" then
            flatten(v, result, depth + 1)
        else
            table.insert(result, v)
        end
    end
    return result
end

return flatten(wf.vars.nested)
```
