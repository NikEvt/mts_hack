-- @source: patterns
-- @framework: general
-- @tags: recursion, algorithm, sort, search, depth, fibonacci, factorial, memoize, binary_search

-- ── Рекурсия с ограничением глубины ────────────────────────────────────────

-- fibonacci рекурсивный с ограничением глубины
local function fibonacci(n, depth, max_depth)
    depth = depth or 0
    max_depth = max_depth or 12
    if depth >= max_depth then
        error(string.format("max recursion depth %d exceeded", max_depth))
    end
    if n <= 0 then return 0 end
    if n == 1 then return 1 end
    return fibonacci(n - 1, depth + 1, max_depth) + fibonacci(n - 2, depth + 1, max_depth)
end

-- factorial рекурсивный с ограничением глубины
local function factorial(n, depth, max_depth)
    depth = depth or 0
    max_depth = max_depth or 20
    if depth >= max_depth then
        error(string.format("max recursion depth %d exceeded", max_depth))
    end
    if n <= 1 then return 1 end
    return n * factorial(n - 1, depth + 1, max_depth)
end

-- ── Хвостовая рекурсия (tail call через аккумулятор) ───────────────────────

-- factorial через аккумулятор (не накапливает стек вызовов)
local function factorial_tail(n, acc)
    acc = acc or 1
    if n <= 1 then return acc end
    return factorial_tail(n - 1, n * acc)
end

-- fibonacci через аккумулятор (O(n) по времени и O(1) по стеку)
local function fibonacci_tail(n, a, b)
    a = a or 0
    b = b or 1
    if n == 0 then return a end
    if n == 1 then return b end
    return fibonacci_tail(n - 1, b, a + b)
end

-- ── Мемоизация через замыкание ──────────────────────────────────────────────

-- fibonacci с кешированием (быстро, без взрыва стека)
local _fib_cache = {}
local function fibonacci_memo(n)
    if n <= 0 then return 0 end
    if n == 1 then return 1 end
    if _fib_cache[n] then return _fib_cache[n] end
    local result = fibonacci_memo(n - 1) + fibonacci_memo(n - 2)
    _fib_cache[n] = result
    return result
end

-- ── Бинарный поиск ──────────────────────────────────────────────────────────

-- итеративный бинарный поиск (массив должен быть отсортирован)
-- возвращает индекс или nil
local function binary_search(arr, target)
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
end

-- рекурсивный бинарный поиск
local function binary_search_rec(arr, target, lo, hi)
    lo = lo or 1
    hi = hi or #arr
    if lo > hi then return nil end
    local mid = math.floor((lo + hi) / 2)
    if arr[mid] == target then return mid end
    if arr[mid] < target then
        return binary_search_rec(arr, target, mid + 1, hi)
    else
        return binary_search_rec(arr, target, lo, mid - 1)
    end
end

-- ── Сортировка ──────────────────────────────────────────────────────────────

-- insertion sort (на месте, стабильный)
local function insertion_sort(arr)
    for i = 2, #arr do
        local key = arr[i]
        local j = i - 1
        while j >= 1 and arr[j] > key do
            arr[j + 1] = arr[j]
            j = j - 1
        end
        arr[j + 1] = key
    end
    return arr
end

-- сортировка с кастомным компаратором через table.sort
local function sort_by_field(arr, field_name, descending)
    local copy = {}
    for _, v in ipairs(arr) do table.insert(copy, v) end
    table.sort(copy, function(a, b)
        local va = tonumber(a[field_name]) or 0
        local vb = tonumber(b[field_name]) or 0
        return descending and (va > vb) or (va < vb)
    end)
    return copy
end

-- ── Обход вложенных таблиц ──────────────────────────────────────────────────

-- рекурсивное выравнивание вложенной таблицы в плоский список
local function flatten(t, result, depth, max_depth)
    result = result or {}
    depth = depth or 0
    max_depth = max_depth or 10
    if depth > max_depth then error("flatten: max depth exceeded") end
    for _, v in ipairs(t) do
        if type(v) == "table" then
            flatten(v, result, depth + 1, max_depth)
        else
            table.insert(result, v)
        end
    end
    return result
end

-- рекурсивный обход словаря (DFS), сбор всех leaf-значений
local function collect_values(t, result, depth, max_depth)
    result = result or {}
    depth = depth or 0
    max_depth = max_depth or 10
    if depth > max_depth then return result end
    for _, v in pairs(t) do
        if type(v) == "table" then
            collect_values(v, result, depth + 1, max_depth)
        else
            table.insert(result, v)
        end
    end
    return result
end
