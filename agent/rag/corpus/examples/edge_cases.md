# Граничные случаи и ловушки

## Числа из строк — всегда tonumber()

Переменные платформы часто приходят как строки, даже если это числа. Всегда явно конвертировать.

```lua
local n = tonumber(wf.vars.amount_n) or 0
local m = tonumber(wf.vars.multiplier_n) or 1
return n * m
```

## Nil-безопасное обращение к полям объекта

Никогда не обращаться к полям без проверки типа.

```lua
local item = wf.vars.item
if type(item) ~= "table" then return nil end
local name = item.name
if name == nil then return "" end
return tostring(name)
```

## Пустой массив — через _utils.array.new()

Если нужно вернуть пустой массив, использовать _utils.array.new(), а не {}.

```lua
local result = _utils.array.new()
-- ... table.insert(result, ...)
return result
```

## Конкатенация строк через .. с явным tostring()

Lua бросает ошибку при конкатенации числа без явного tostring.

```lua
local id  = tostring(wf.vars.id_n)
local sep = "-"
local tag = tostring(wf.vars.tag_s)
return id .. sep .. tag
```

## Безопасный tonumber с дефолтом

Никогда не использовать результат tonumber() без проверки на nil.

```lua
local value = tonumber(wf.vars.input) or 0
```

## Итерация по массиву — ipairs, не pairs

pairs может вернуть нечисловые ключи и не гарантирует порядок.

```lua
for i, item in ipairs(wf.vars.items) do
    -- i всегда 1,2,3... item — значение
end
```

## Сортировка копии, а не оригинала

table.sort меняет массив на месте. Если нужно сохранить оригинал — копировать.

```lua
local arr = {}
for _, v in ipairs(wf.vars.items) do table.insert(arr, v) end
table.sort(arr, function(a, b) return a.score > b.score end)
return arr
```

## Инициализация накопителя перед циклом

Всегда объявлять накопитель до цикла.

```lua
local total = 0
local count = 0
for _, v in ipairs(wf.vars.values) do
    total = total + (tonumber(v) or 0)
    count = count + 1
end
return count > 0 and total / count or 0
```

## Проверка типа перед #

Оператор # работает только с таблицами и строками. Проверять тип.

```lua
local arr = wf.vars.items
if type(arr) ~= "table" then return 0 end
return #arr
```

## Сравнение строк без учёта регистра

```lua
local a = string.lower(tostring(wf.vars.status_s))
local b = string.lower("active")
return a == b
```

## Безопасный pcall для рискованных операций

Оборачивать tonumber на нестандартных форматах.

```lua
local ok, result = pcall(function()
    local s = tostring(wf.vars.weird_number)
    s = s:gsub(",", ".")         -- "1,5" → "1.5"
    return assert(tonumber(s))
end)
return ok and result or 0
```

## Множественный возврат из match — проверить nil

string.match возвращает nil если не совпало.

```lua
local s = tostring(wf.vars.input_s)
local y, m, d = string.match(s, "(%d%d%d%d)-(%d%d)-(%d%d)")
if not y then return nil end   -- проверка до использования
return tonumber(y) * 10000 + tonumber(m) * 100 + tonumber(d)
```

## Глобальный gsub возвращает два значения

Первый — строка, второй — количество замен. Оборачивать в () чтобы взять только строку.

```lua
local cleaned = (tostring(wf.vars.input_s):gsub("%s+", ""))
return cleaned
```

## Индексы в Lua — с 1, не с 0

```lua
local arr = wf.vars.items
local first = arr[1]    -- первый элемент
local last  = arr[#arr] -- последний элемент
-- arr[0] → nil (не ошибка, но неожиданно)
```

## Проверка пустой строки

Пустая строка "" — truthy в Lua. Проверять явно.

```lua
local s = tostring(wf.vars.name_s or "")
if s == "" or s == "nil" then
    return "unknown"
end
return s
```
