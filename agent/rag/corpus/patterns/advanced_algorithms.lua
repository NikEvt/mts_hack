-- @source: patterns
-- @framework: general
-- @tags: mergesort, quicksort, dp, lcs, lis, knapsack, sliding_window, two_pointer,
--        prefix_sum, kadane, coin_change, edit_distance, matrix

-- ══════════════════════════════════════════════════════════════════════════════
-- СОРТИРОВКИ
-- ══════════════════════════════════════════════════════════════════════════════

-- merge_sort: стабильная сортировка O(n log n), не мутирует входной массив
local function merge_sort(arr, cmp)
    cmp = cmp or function(a, b) return a < b end
    local n = #arr
    if n <= 1 then
        local copy = _utils.array.new()
        for _, v in ipairs(arr) do table.insert(copy, v) end
        return copy
    end
    local mid   = math.floor(n / 2)
    local left  = _utils.array.new()
    local right = _utils.array.new()
    for i = 1, mid do     table.insert(left,  arr[i]) end
    for i = mid+1, n do   table.insert(right, arr[i]) end
    left  = merge_sort(left,  cmp)
    right = merge_sort(right, cmp)
    -- слияние
    local result = _utils.array.new()
    local li, ri = 1, 1
    while li <= #left and ri <= #right do
        if cmp(left[li], right[ri]) then
            table.insert(result, left[li]);  li = li + 1
        else
            table.insert(result, right[ri]); ri = ri + 1
        end
    end
    while li <= #left  do table.insert(result, left[li]);  li = li + 1 end
    while ri <= #right do table.insert(result, right[ri]); ri = ri + 1 end
    return result
end

-- quick_sort: in-place, нестабильный, O(n log n) average
local function quick_sort(arr, lo, hi, cmp)
    cmp = cmp or function(a, b) return a < b end
    lo  = lo or 1
    hi  = hi or #arr
    if lo >= hi then return end
    -- partition (last element as pivot)
    local pivot = arr[hi]
    local i = lo - 1
    for j = lo, hi - 1 do
        if cmp(arr[j], pivot) then
            i = i + 1
            arr[i], arr[j] = arr[j], arr[i]
        end
    end
    arr[i + 1], arr[hi] = arr[hi], arr[i + 1]
    local p = i + 1
    quick_sort(arr, lo, p - 1, cmp)
    quick_sort(arr, p + 1, hi, cmp)
end

-- counting_sort: для неотрицательных целых чисел [0..max_val]
local function counting_sort(arr, max_val)
    local counts = {}
    for i = 0, max_val do counts[i] = 0 end
    for _, v in ipairs(arr) do
        local iv = math.floor(tonumber(v) or 0)
        counts[iv] = (counts[iv] or 0) + 1
    end
    local result = _utils.array.new()
    for i = 0, max_val do
        for _ = 1, (counts[i] or 0) do
            table.insert(result, i)
        end
    end
    return result
end

-- ══════════════════════════════════════════════════════════════════════════════
-- ТЕХНИКА ДВУХ УКАЗАТЕЛЕЙ (Two Pointers)
-- ══════════════════════════════════════════════════════════════════════════════

-- two_sum_sorted: найти пару индексов в отсортированном массиве, дающих target
-- Возвращает {i, j} (1-based) или nil
local function two_sum_sorted(arr, target)
    local lo, hi = 1, #arr
    while lo < hi do
        local s = arr[lo] + arr[hi]
        if s == target then return {lo, hi}
        elseif s < target then lo = lo + 1
        else                   hi = hi - 1
        end
    end
    return nil
end

-- three_sum: все уникальные тройки из массива, дающие 0
local function three_sum(arr)
    local sorted = {}
    for _, v in ipairs(arr) do table.insert(sorted, v) end
    table.sort(sorted)
    local result = _utils.array.new()
    local n = #sorted
    for i = 1, n - 2 do
        if i > 1 and sorted[i] == sorted[i-1] then goto continue end
        local lo, hi = i + 1, n
        while lo < hi do
            local s = sorted[i] + sorted[lo] + sorted[hi]
            if s == 0 then
                table.insert(result, {sorted[i], sorted[lo], sorted[hi]})
                while lo < hi and sorted[lo] == sorted[lo+1] do lo = lo + 1 end
                while lo < hi and sorted[hi] == sorted[hi-1] do hi = hi - 1 end
                lo = lo + 1; hi = hi - 1
            elseif s < 0 then lo = lo + 1
            else               hi = hi - 1
            end
        end
        ::continue::
    end
    return result
end

-- remove_duplicates_sorted: удалить дубликаты из отсортированного массива (in-place)
-- Возвращает длину уникального префикса
local function remove_duplicates_sorted(arr)
    if #arr == 0 then return 0 end
    local k = 1
    for i = 2, #arr do
        if arr[i] ~= arr[k] then
            k = k + 1
            arr[k] = arr[i]
        end
    end
    return k
end

-- ══════════════════════════════════════════════════════════════════════════════
-- СКОЛЬЗЯЩЕЕ ОКНО (Sliding Window)
-- ══════════════════════════════════════════════════════════════════════════════

-- max_sum_subarray_k: максимальная сумма подмассива длины k
local function max_sum_subarray_k(arr, k)
    local n = #arr
    if n < k then return nil end
    local window_sum = 0
    for i = 1, k do window_sum = window_sum + (tonumber(arr[i]) or 0) end
    local max_sum = window_sum
    for i = k + 1, n do
        window_sum = window_sum + (tonumber(arr[i]) or 0)
                                - (tonumber(arr[i - k]) or 0)
        if window_sum > max_sum then max_sum = window_sum end
    end
    return max_sum
end

-- longest_unique_substr: длина наибольшей подстроки без повторяющихся символов
local function longest_unique_substr(s)
    local char_idx = {}
    local max_len  = 0
    local lo       = 1
    for hi = 1, #s do
        local ch = string.sub(s, hi, hi)
        if char_idx[ch] and char_idx[ch] >= lo then
            lo = char_idx[ch] + 1
        end
        char_idx[ch] = hi
        if hi - lo + 1 > max_len then max_len = hi - lo + 1 end
    end
    return max_len
end

-- min_window_with_k_distinct: минимальное окно, содержащее k различных символов
local function min_window_k_distinct(s, k)
    local freq  = {}
    local dist  = 0
    local lo    = 1
    local min_l = math.huge
    local min_start = 1
    for hi = 1, #s do
        local ch = string.sub(s, hi, hi)
        if (freq[ch] or 0) == 0 then dist = dist + 1 end
        freq[ch] = (freq[ch] or 0) + 1
        while dist > k do
            local lch = string.sub(s, lo, lo)
            freq[lch] = freq[lch] - 1
            if freq[lch] == 0 then dist = dist - 1 end
            lo = lo + 1
        end
        if hi - lo + 1 < min_l then
            min_l = hi - lo + 1
            min_start = lo
        end
    end
    if min_l == math.huge then return "" end
    return string.sub(s, min_start, min_start + min_l - 1)
end

-- ══════════════════════════════════════════════════════════════════════════════
-- ПРЕФИКСНЫЕ СУММЫ
-- ══════════════════════════════════════════════════════════════════════════════

-- prefix_sum: построить массив префиксных сумм
-- prefix[i] = arr[1] + ... + arr[i], prefix[0] = 0
local function prefix_sum(arr)
    local ps = {[0] = 0}
    for i, v in ipairs(arr) do
        ps[i] = ps[i-1] + (tonumber(v) or 0)
    end
    return ps
end

-- range_sum: сумма arr[l..r] (1-based) за O(1) по prefix_sum
local function range_sum(ps, l, r)
    return ps[r] - ps[l - 1]
end

-- subarray_sum_equals_k: количество подмассивов с суммой = k
local function subarray_sum_equals_k(arr, k)
    local prefix_counts = {[0] = 1}
    local current_sum   = 0
    local count         = 0
    for _, v in ipairs(arr) do
        current_sum = current_sum + (tonumber(v) or 0)
        local need  = current_sum - k
        count       = count + (prefix_counts[need] or 0)
        prefix_counts[current_sum] = (prefix_counts[current_sum] or 0) + 1
    end
    return count
end

-- ══════════════════════════════════════════════════════════════════════════════
-- ДИНАМИЧЕСКОЕ ПРОГРАММИРОВАНИЕ
-- ══════════════════════════════════════════════════════════════════════════════

-- kadane: максимальная сумма непрерывного подмассива (алгоритм Кадане)
-- Возвращает {max_sum, start_idx, end_idx}
local function kadane(arr)
    local max_sum  = -math.huge
    local cur_sum  = 0
    local best_l, best_r = 1, 1
    local cur_l = 1
    for i, v in ipairs(arr) do
        local num = tonumber(v) or 0
        cur_sum = cur_sum + num
        if cur_sum > max_sum then
            max_sum = cur_sum
            best_l  = cur_l
            best_r  = i
        end
        if cur_sum < 0 then
            cur_sum = 0
            cur_l   = i + 1
        end
    end
    return max_sum, best_l, best_r
end

-- lcs: длина наибольшей общей подпоследовательности (Longest Common Subsequence)
local function lcs_length(a, b)
    local m, n = #a, #b
    -- dp[i][j] = LCS длина для a[1..i] и b[1..j]
    local dp = {}
    for i = 0, m do
        dp[i] = {}
        for j = 0, n do dp[i][j] = 0 end
    end
    for i = 1, m do
        for j = 1, n do
            if string.sub(a, i, i) == string.sub(b, j, j) then
                dp[i][j] = dp[i-1][j-1] + 1
            else
                dp[i][j] = math.max(dp[i-1][j], dp[i][j-1])
            end
        end
    end
    return dp[m][n]
end

-- lcs_string: восстановить одну из LCS строк
local function lcs_string(a, b)
    local m, n = #a, #b
    local dp = {}
    for i = 0, m do
        dp[i] = {}
        for j = 0, n do dp[i][j] = 0 end
    end
    for i = 1, m do
        for j = 1, n do
            if string.sub(a, i, i) == string.sub(b, j, j) then
                dp[i][j] = dp[i-1][j-1] + 1
            else
                dp[i][j] = math.max(dp[i-1][j], dp[i][j-1])
            end
        end
    end
    -- восстановление
    local result = {}
    local i, j = m, n
    while i > 0 and j > 0 do
        if string.sub(a, i, i) == string.sub(b, j, j) then
            table.insert(result, 1, string.sub(a, i, i))
            i = i - 1; j = j - 1
        elseif dp[i-1][j] > dp[i][j-1] then
            i = i - 1
        else
            j = j - 1
        end
    end
    return table.concat(result)
end

-- edit_distance: расстояние Левенштейна между строками a и b
local function edit_distance(a, b)
    local m, n = #a, #b
    local dp = {}
    for i = 0, m do dp[i] = {} end
    for i = 0, m do dp[i][0] = i end
    for j = 0, n do dp[0][j] = j end
    for i = 1, m do
        for j = 1, n do
            if string.sub(a, i, i) == string.sub(b, j, j) then
                dp[i][j] = dp[i-1][j-1]
            else
                dp[i][j] = 1 + math.min(dp[i-1][j], dp[i][j-1], dp[i-1][j-1])
            end
        end
    end
    return dp[m][n]
end

-- lis: длина наибольшей возрастающей подпоследовательности (O(n log n))
local function lis_length(arr)
    local tails = _utils.array.new()   -- tails[i] = минимальный хвост LIS длины i+1
    for _, v in ipairs(arr) do
        local num = tonumber(v) or 0
        -- бинарный поиск места вставки
        local lo, hi = 1, #tails
        while lo <= hi do
            local mid = math.floor((lo + hi) / 2)
            if tails[mid] < num then lo = mid + 1 else hi = mid - 1 end
        end
        tails[lo] = num
    end
    return #tails
end

-- knapsack_01: 0/1 рюкзак — максимальная стоимость при ограничении веса W
-- items = [{w=..., v=...}, ...]
local function knapsack_01(items, W)
    local n  = #items
    -- dp[j] = max стоимость при ёмкости j
    local dp = {}
    for j = 0, W do dp[j] = 0 end
    for i = 1, n do
        local wi = items[i].w
        local vi = items[i].v
        for j = W, wi, -1 do
            local with = dp[j - wi] + vi
            if with > dp[j] then dp[j] = with end
        end
    end
    return dp[W]
end

-- coin_change: минимальное количество монет для суммы amount
-- coins = [1, 5, 10, ...]
-- Возвращает количество монет или -1 если невозможно
local function coin_change(coins, amount)
    local INF = amount + 1
    local dp  = {}
    for i = 0, amount do dp[i] = INF end
    dp[0] = 0
    for i = 1, amount do
        for _, c in ipairs(coins) do
            if c <= i and dp[i - c] + 1 < dp[i] then
                dp[i] = dp[i - c] + 1
            end
        end
    end
    return dp[amount] < INF and dp[amount] or -1
end

-- coin_change_ways: количество комбинаций, чтобы набрать amount (порядок не важен)
local function coin_change_ways(coins, amount)
    local dp = {}
    for i = 0, amount do dp[i] = 0 end
    dp[0] = 1
    for _, c in ipairs(coins) do
        for i = c, amount do
            dp[i] = dp[i] + dp[i - c]
        end
    end
    return dp[amount]
end

-- climbing_stairs: сколькими способами подняться на n ступенек (1 или 2 за раз)
local function climbing_stairs(n)
    if n <= 2 then return n end
    local a, b = 1, 2
    for _ = 3, n do
        a, b = b, a + b
    end
    return b
end

-- house_robber: максимальная сумма без двух соседних домов
local function house_robber(nums)
    local n = #nums
    if n == 0 then return 0 end
    if n == 1 then return tonumber(nums[1]) or 0 end
    local prev2 = tonumber(nums[1]) or 0
    local prev1 = math.max(prev2, tonumber(nums[2]) or 0)
    for i = 3, n do
        local cur = math.max(prev1, prev2 + (tonumber(nums[i]) or 0))
        prev2 = prev1
        prev1 = cur
    end
    return prev1
end

-- word_break: можно ли составить строку s из слов словаря dict
local function word_break(s, dict)
    local word_set = {}
    for _, w in ipairs(dict) do word_set[w] = true end
    local n  = #s
    local dp = {}
    for i = 0, n do dp[i] = false end
    dp[0] = true
    for i = 1, n do
        for j = 0, i - 1 do
            if dp[j] and word_set[string.sub(s, j + 1, i)] then
                dp[i] = true; break
            end
        end
    end
    return dp[n]
end

-- ══════════════════════════════════════════════════════════════════════════════
-- МАТРИЦА
-- ══════════════════════════════════════════════════════════════════════════════

-- matrix_new: создать матрицу n×m с начальным значением val
local function matrix_new(n, m, val)
    local mat = _utils.array.new()
    for i = 1, n do
        mat[i] = _utils.array.new()
        for j = 1, m do mat[i][j] = val end
    end
    return mat
end

-- matrix_multiply: умножение матриц A(n×k) × B(k×m)
local function matrix_multiply(A, B)
    local n = #A
    local k = #B
    local m = #B[1]
    local C = matrix_new(n, m, 0)
    for i = 1, n do
        for j = 1, m do
            local sum = 0
            for r = 1, k do
                sum = sum + A[i][r] * B[r][j]
            end
            C[i][j] = sum
        end
    end
    return C
end

-- matrix_rotate_90: повернуть матрицу n×n на 90° по часовой стрелке (in-place)
local function matrix_rotate_90(mat)
    local n = #mat
    -- транспонировать
    for i = 1, n do
        for j = i + 1, n do
            mat[i][j], mat[j][i] = mat[j][i], mat[i][j]
        end
    end
    -- отразить по вертикали
    for i = 1, n do
        local lo, hi = 1, n
        while lo < hi do
            mat[i][lo], mat[i][hi] = mat[i][hi], mat[i][lo]
            lo = lo + 1; hi = hi - 1
        end
    end
end

-- spiral_order: обход матрицы по спирали
local function spiral_order(mat)
    local result = _utils.array.new()
    if #mat == 0 then return result end
    local top, bottom = 1, #mat
    local left, right = 1, #mat[1]
    while top <= bottom and left <= right do
        for j = left, right do table.insert(result, mat[top][j]) end
        top = top + 1
        for i = top, bottom do table.insert(result, mat[i][right]) end
        right = right - 1
        if top <= bottom then
            for j = right, left, -1 do table.insert(result, mat[bottom][j]) end
            bottom = bottom - 1
        end
        if left <= right then
            for i = bottom, top, -1 do table.insert(result, mat[i][left]) end
            left = left + 1
        end
    end
    return result
end

-- number_of_islands: подсчёт связных компонент (1=суша, 0=вода)
-- grid — массив массивов строк "0"/"1" или чисел 0/1
local function number_of_islands(grid)
    local rows = #grid
    if rows == 0 then return 0 end
    local cols  = #grid[1]
    local count = 0
    -- DFS итеративный
    for i = 1, rows do
        for j = 1, cols do
            if tostring(grid[i][j]) == "1" then
                count = count + 1
                -- BFS flood-fill
                local q = _utils.array.new()
                table.insert(q, {i, j})
                grid[i][j] = "0"
                local head = 1
                while head <= #q do
                    local pos = q[head]; head = head + 1
                    local r, c = pos[1], pos[2]
                    local dirs = {{-1,0},{1,0},{0,-1},{0,1}}
                    for _, d in ipairs(dirs) do
                        local nr, nc = r + d[1], c + d[2]
                        if nr >= 1 and nr <= rows and nc >= 1 and nc <= cols
                           and tostring(grid[nr][nc]) == "1" then
                            grid[nr][nc] = "0"
                            table.insert(q, {nr, nc})
                        end
                    end
                end
            end
        end
    end
    return count
end

-- ══════════════════════════════════════════════════════════════════════════════
-- СТРОКОВЫЕ АЛГОРИТМЫ
-- ══════════════════════════════════════════════════════════════════════════════

-- is_palindrome: проверка палиндрома (только буквы/цифры, без учёта регистра)
local function is_palindrome(s)
    local cleaned = {}
    for i = 1, #s do
        local ch = string.lower(string.sub(s, i, i))
        if ch:match("[%a%d]") then table.insert(cleaned, ch) end
    end
    local lo, hi = 1, #cleaned
    while lo < hi do
        if cleaned[lo] ~= cleaned[hi] then return false end
        lo = lo + 1; hi = hi - 1
    end
    return true
end

-- is_anagram: проверка — являются ли строки анаграммами
local function is_anagram(s, t)
    if #s ~= #t then return false end
    local counts = {}
    for i = 1, #s do
        local ch = string.sub(s, i, i)
        counts[ch] = (counts[ch] or 0) + 1
    end
    for i = 1, #t do
        local ch = string.sub(t, i, i)
        counts[ch] = (counts[ch] or 0) - 1
        if counts[ch] < 0 then return false end
    end
    return true
end

-- roman_to_int: римские цифры → арабское число
local function roman_to_int(s)
    local val = { I=1, V=5, X=10, L=50, C=100, D=500, M=1000 }
    local result = 0
    local prev   = 0
    for i = #s, 1, -1 do
        local cur = val[string.sub(s, i, i)] or 0
        if cur < prev then result = result - cur else result = result + cur end
        prev = cur
    end
    return result
end

-- int_to_roman: арабское число → римские цифры (1 ≤ n ≤ 3999)
local function int_to_roman(n)
    local vals  = {1000,900,500,400,100,90,50,40,10,9,5,4,1}
    local syms  = {"M","CM","D","CD","C","XC","L","XL","X","IX","V","IV","I"}
    local result = {}
    for i, v in ipairs(vals) do
        while n >= v do
            table.insert(result, syms[i])
            n = n - v
        end
    end
    return table.concat(result)
end

-- valid_parentheses: проверить корректность скобочной последовательности
local function valid_parentheses(s)
    local stack = _utils.array.new()
    local match = { [")"]="(", ["]"]="[", ["}"]= "{" }
    for i = 1, #s do
        local ch = string.sub(s, i, i)
        if ch == "(" or ch == "[" or ch == "{" then
            table.insert(stack, ch)
        elseif match[ch] then
            if #stack == 0 or stack[#stack] ~= match[ch] then
                return false
            end
            stack[#stack] = nil
        end
    end
    return #stack == 0
end
