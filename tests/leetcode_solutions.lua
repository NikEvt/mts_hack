-- =============================================================================
-- LeetCode Solutions in Lua
-- Решения классических задач LeetCode, адаптированные под платформу LocalScript.
-- Среда выполнения: LuaJ 5.2 sandbox (нет os.time, io, require).
-- Все решения работают с данными через wf.vars.
-- =============================================================================


-- -----------------------------------------------------------------------------
-- LeetCode #1 — Two Sum
-- https://leetcode.com/problems/two-sum/
--
-- Задача: Дан массив целых чисел nums и число target.
--         Найди два числа, сумма которых равна target.
--         Верни их индексы. Ровно одно решение гарантировано.
--
-- Пример: nums = [2,7,11,15], target = 9  →  [1, 2]
--
-- Сложность: O(n) время, O(n) память
-- Подход: хэш-таблица — для каждого элемента ищем дополнение до target
-- -----------------------------------------------------------------------------
local function two_sum()
    local nums   = wf.vars.amounts
    local target = wf.vars.target
    local seen   = {}                      -- значение → индекс
    for i, v in ipairs(nums) do
        local complement = target - v
        if seen[complement] then
            return { seen[complement], i } -- нашли пару
        end
        seen[v] = i
    end
    return nil
end

return two_sum()


-- -----------------------------------------------------------------------------
-- LeetCode #20 — Valid Parentheses
-- https://leetcode.com/problems/valid-parentheses/
--
-- Задача: Дана строка из символов '(', ')', '{', '}', '[', ']'.
--         Определи, является ли строка корректной:
--         каждая открывающая закрывается своей закрывающей в правильном порядке.
--
-- Пример: s = "()[]{}"   →  true
--         s = "([)]"     →  false
--         s = "{[]}"     →  true
--
-- Сложность: O(n) время, O(n) память
-- Подход: стек — кладём открывающие, при закрывающей сверяем вершину
-- -----------------------------------------------------------------------------
local function valid_parentheses()
    local s        = wf.vars.template
    local stack    = {}
    local matching = { [')'] = '(', [']'] = '[', ['}'] = '{' }
    for i = 1, #s do
        local c = s:sub(i, i)
        if c == '(' or c == '[' or c == '{' then
            table.insert(stack, c)
        elseif matching[c] then
            if #stack == 0 or stack[#stack] ~= matching[c] then
                return false
            end
            table.remove(stack)
        end
    end
    return #stack == 0
end

return valid_parentheses()


-- -----------------------------------------------------------------------------
-- LeetCode #21 — Merge Two Sorted Lists (вариант для массивов)
-- https://leetcode.com/problems/merge-two-sorted-lists/
--
-- Задача: Даны два отсортированных по возрастанию массива.
--         Слей их в один отсортированный массив и верни.
--
-- Пример: a = [1,3,5], b = [2,4,6]  →  [1,2,3,4,5,6]
--
-- Сложность: O(n + m) время, O(n + m) память
-- Подход: два указателя — берём меньший из двух текущих элементов
-- -----------------------------------------------------------------------------
local function merge_sorted()
    local a      = wf.vars.queue_a
    local b      = wf.vars.queue_b
    local result = _utils.array.new()
    local i, j  = 1, 1
    while i <= #a and j <= #b do
        if a[i] <= b[j] then
            table.insert(result, a[i]); i = i + 1
        else
            table.insert(result, b[j]); j = j + 1
        end
    end
    while i <= #a do table.insert(result, a[i]); i = i + 1 end
    while j <= #b do table.insert(result, b[j]); j = j + 1 end
    return result
end

return merge_sorted()


-- -----------------------------------------------------------------------------
-- LeetCode #53 — Maximum Subarray
-- https://leetcode.com/problems/maximum-subarray/
--
-- Задача: Дан массив целых чисел nums (могут быть отрицательными).
--         Найди непрерывный подмассив с наибольшей суммой и верни эту сумму.
--
-- Пример: nums = [-2,1,-3,4,-1,2,1,-5,4]  →  6  (подмассив [4,-1,2,1])
--
-- Сложность: O(n) время, O(1) память
-- Подход: алгоритм Кадана — cur = max(nums[i], cur + nums[i])
-- -----------------------------------------------------------------------------
local function max_subarray()
    local pnl     = wf.vars.daily_pnl
    local max_sum = pnl[1]
    local cur_sum = pnl[1]
    for i = 2, #pnl do
        -- продолжаем накапливать или начинаем новый подмассив с текущего элемента
        if cur_sum + pnl[i] > pnl[i] then
            cur_sum = cur_sum + pnl[i]
        else
            cur_sum = pnl[i]
        end
        if cur_sum > max_sum then
            max_sum = cur_sum
        end
    end
    return max_sum
end

return max_subarray()


-- -----------------------------------------------------------------------------
-- LeetCode #121 — Best Time to Buy and Sell Stock
-- https://leetcode.com/problems/best-time-to-buy-and-sell-stock/
--
-- Задача: Дан массив prices, где prices[i] — цена акции в день i.
--         Выбери один день для покупки и один последующий для продажи
--         так, чтобы максимизировать прибыль. Верни максимальную прибыль.
--         Если прибыль невозможна — верни 0.
--
-- Пример: prices = [7,1,5,3,6,4]  →  5  (купить за 1, продать за 6)
--         prices = [7,6,4,3,1]    →  0  (цена только падает)
--
-- Сложность: O(n) время, O(1) память
-- Подход: идём слева, фиксируем минимум и проверяем прибыль в каждой точке
-- -----------------------------------------------------------------------------
local function max_profit()
    local prices     = wf.vars.prices
    local min_price  = prices[1]
    local max_profit = 0
    for i = 2, #prices do
        local profit = prices[i] - min_price
        if profit > max_profit  then max_profit = profit   end
        if prices[i] < min_price then min_price = prices[i] end
    end
    return max_profit
end

return max_profit()


-- -----------------------------------------------------------------------------
-- LeetCode #217 — Contains Duplicate
-- https://leetcode.com/problems/contains-duplicate/
--
-- Задача: Дан массив целых чисел nums.
--         Верни true, если хотя бы одно значение встречается дважды.
--         Верни false, если все элементы уникальны.
--
-- Пример: nums = [1,2,3,1]  →  true
--         nums = [1,2,3,4]  →  false
--
-- Сложность: O(n) время, O(n) память
-- Подход: хэш-множество — при первом повторении сразу возвращаем true
-- -----------------------------------------------------------------------------
local function contains_duplicate()
    local ids  = wf.vars.order_ids
    local seen = {}
    for _, id in ipairs(ids) do
        if seen[id] then return true end
        seen[id] = true
    end
    return false
end

return contains_duplicate()


-- -----------------------------------------------------------------------------
-- LeetCode #238 — Product of Array Except Self
-- https://leetcode.com/problems/product-of-array-except-self/
--
-- Задача: Дан массив nums. Верни массив answer, где answer[i] равен
--         произведению всех элементов nums, кроме nums[i].
--         Решить за O(n) без использования деления.
--
-- Пример: nums = [1,2,3,4]  →  [24,12,8,6]
--
-- Сложность: O(n) время, O(n) память (не считая выходного массива)
-- Подход: два прохода — префиксные произведения слева, суффиксные справа
-- -----------------------------------------------------------------------------
local function product_except_self()
    local rates  = wf.vars.rates
    local n      = #rates
    local result = {}

    -- Первый проход (слева направо): result[i] = произведение rates[1..i-1]
    local prefix = 1
    for i = 1, n do
        result[i] = prefix
        prefix    = prefix * rates[i]
    end

    -- Второй проход (справа налево): домножаем на произведение rates[i+1..n]
    local suffix = 1
    for i = n, 1, -1 do
        result[i] = result[i] * suffix
        suffix    = suffix * rates[i]
    end

    return result
end

return product_except_self()


-- -----------------------------------------------------------------------------
-- LeetCode #704 — Binary Search
-- https://leetcode.com/problems/binary-search/
--
-- Задача: Дан отсортированный по возрастанию массив целых чисел nums и target.
--         Найди индекс target в массиве, используя бинарный поиск.
--         Если target отсутствует — верни -1.
--         Индексация 1-based (в соответствии с Lua).
--
-- Пример: nums = [10,25,37,49,56,73,88,100], target = 56  →  5
--         nums = [10,25,37,49,56,73,88,100], target = 50  →  -1
--
-- Сложность: O(log n) время, O(1) память
-- Подход: классический бинарный поиск с двумя указателями lo/hi
-- -----------------------------------------------------------------------------
local function binary_search()
    local list   = wf.vars.price_list
    local target = wf.vars.target_price
    local lo, hi = 1, #list
    while lo <= hi do
        local mid = math.floor((lo + hi) / 2)
        if list[mid] == target then
            return mid          -- нашли: возвращаем 1-based индекс
        elseif list[mid] < target then
            lo = mid + 1        -- ищем в правой половине
        else
            hi = mid - 1        -- ищем в левой половине
        end
    end
    return -1                   -- не найдено
end

return binary_search()
