# LeetCode Easy — решения на Lua 5.2

Все решения совместимы с sandbox-ограничениями:
- запрещены: `os`, `io`, `package`, `dofile`, `loadfile`, `require`, `debug`
- разрешены: `math`, `string`, `table`, `tonumber`, `tostring`, `type`, `ipairs`, `pairs`,
  `pcall`, `assert`, `error`, `setmetatable`, `getmetatable`, `rawget`, `rawset`, `rawlen`, `select`
- платформа: `wf.vars` (входные данные), `_utils.array.new()` (пустой массив)

---

## #1 Two Sum — найти два индекса, дающих target

Дан массив чисел и число target. Найти индексы двух чисел, сумма которых равна target.

```lua
local nums   = wf.vars.nums     -- массив чисел
local target = tonumber(wf.vars.target_n) or 0
local seen   = {}  -- {значение → индекс}
for i, v in ipairs(nums) do
    local num  = tonumber(v) or 0
    local need = target - num
    if seen[need] ~= nil then
        return {seen[need], i}
    end
    seen[num] = i
end
return nil
```

---

## #9 Palindrome Number — число-палиндром

```lua
local x = tonumber(wf.vars.x_n) or 0
if x < 0 then return false end
local s = tostring(x)
local lo, hi = 1, #s
while lo < hi do
    if string.sub(s, lo, lo) ~= string.sub(s, hi, hi) then return false end
    lo = lo + 1; hi = hi - 1
end
return true
```

---

## #13 Roman to Integer — римские цифры в число

```lua
local s   = tostring(wf.vars.roman_s)
local val = { I=1, V=5, X=10, L=50, C=100, D=500, M=1000 }
local result = 0
local prev   = 0
for i = #s, 1, -1 do
    local cur = val[string.sub(s, i, i)] or 0
    if cur < prev then result = result - cur else result = result + cur end
    prev = cur
end
return result
```

---

## #14 Longest Common Prefix — наибольший общий префикс

```lua
local strs = wf.vars.strs  -- массив строк
if #strs == 0 then return "" end
local prefix = tostring(strs[1])
for i = 2, #strs do
    local s = tostring(strs[i])
    -- сокращать prefix пока не станет префиксом s
    while string.sub(s, 1, #prefix) ~= prefix do
        prefix = string.sub(prefix, 1, #prefix - 1)
        if prefix == "" then return "" end
    end
end
return prefix
```

---

## #20 Valid Parentheses — корректность скобок

```lua
local s     = tostring(wf.vars.s_s)
local stack = _utils.array.new()
local match = { [")"]="(", ["]"]="[", ["}"]="{" }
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
```

---

## #21 Merge Two Sorted Arrays — слияние двух отсортированных массивов

```lua
local a = wf.vars.a  -- отсортированный массив
local b = wf.vars.b  -- отсортированный массив
local result = _utils.array.new()
local i, j = 1, 1
while i <= #a and j <= #b do
    local va = tonumber(a[i]) or 0
    local vb = tonumber(b[j]) or 0
    if va <= vb then
        table.insert(result, va); i = i + 1
    else
        table.insert(result, vb); j = j + 1
    end
end
while i <= #a do table.insert(result, tonumber(a[i]) or 0); i = i + 1 end
while j <= #b do table.insert(result, tonumber(b[j]) or 0); j = j + 1 end
return result
```

---

## #26 Remove Duplicates from Sorted Array — убрать дубликаты

```lua
local nums = wf.vars.nums
if #nums == 0 then return 0 end
local k = 1
for i = 2, #nums do
    if nums[i] ~= nums[k] then
        k = k + 1
        nums[k] = nums[i]
    end
end
return k
```

---

## #35 Search Insert Position — позиция вставки (бинарный поиск)

```lua
local nums   = wf.vars.nums
local target = tonumber(wf.vars.target_n) or 0
local lo, hi = 1, #nums
while lo <= hi do
    local mid = math.floor((lo + hi) / 2)
    local v   = tonumber(nums[mid]) or 0
    if v == target then return mid
    elseif v < target  then lo = mid + 1
    else                    hi = mid - 1
    end
end
return lo
```

---

## #53 Maximum Subarray — максимальная сумма подмассива (Кадане)

```lua
local nums    = wf.vars.nums
local max_sum = -math.huge
local cur_sum = 0
for _, v in ipairs(nums) do
    local num = tonumber(v) or 0
    cur_sum   = math.max(num, cur_sum + num)
    if cur_sum > max_sum then max_sum = cur_sum end
end
return max_sum
```

---

## #66 Plus One — прибавить 1 к числу, представленному массивом цифр

```lua
local digits = wf.vars.digits
local carry  = 1
for i = #digits, 1, -1 do
    local s = (tonumber(digits[i]) or 0) + carry
    digits[i] = s % 10
    carry      = math.floor(s / 10)
end
if carry > 0 then table.insert(digits, 1, carry) end
return digits
```

---

## #70 Climbing Stairs — количество способов подняться на n ступенек

```lua
local n = tonumber(wf.vars.n_n) or 1
if n <= 2 then return n end
local a, b = 1, 2
for _ = 3, n do a, b = b, a + b end
return b
```

---

## #83 Remove Duplicates from Sorted Linked List (через массив)

```lua
local vals   = wf.vars.vals  -- массив значений связного списка
local result = _utils.array.new()
local prev   = nil
for _, v in ipairs(vals) do
    if v ~= prev then table.insert(result, v) end
    prev = v
end
return result
```

---

## #88 Merge Sorted Array — слияние массивов (in-place, без доп. памяти)

```lua
local nums1 = wf.vars.nums1  -- длина m+n, хвост нулевой
local m      = tonumber(wf.vars.m_n) or 0
local nums2 = wf.vars.nums2
local n      = tonumber(wf.vars.n_n) or 0
local i, j, k = m, n, m + n
while i >= 1 and j >= 1 do
    local a = tonumber(nums1[i]) or 0
    local b = tonumber(nums2[j]) or 0
    if a > b then
        nums1[k] = a; i = i - 1
    else
        nums1[k] = b; j = j - 1
    end
    k = k - 1
end
while j >= 1 do
    nums1[k] = tonumber(nums2[j]) or 0
    j = j - 1; k = k - 1
end
return nums1
```

---

## #100 Same Tree — совпадение двух деревьев (через массив BFS-уровней)

```lua
-- Деревья переданы как массивы BFS-уровней (nil для отсутствующего узла)
local p = wf.vars.p  -- [1, 2, 3, ...]
local q = wf.vars.q
if #p ~= #q then return false end
for i = 1, math.max(#p, #q) do
    local pv = p[i]; local qv = q[i]
    if tostring(pv) ~= tostring(qv) then return false end
end
return true
```

---

## #104 Maximum Depth of Binary Tree — глубина дерева

```lua
-- Дерево в виде массива BFS: tree[1]=root, tree[2i]=left, tree[2i+1]=right
local tree = wf.vars.tree
local function depth(i, d)
    if i > #tree or tree[i] == nil then return d - 1 end
    return math.max(depth(2*i, d+1), depth(2*i+1, d+1))
end
return depth(1, 1)
```

---

## #118 Pascal's Triangle — треугольник Паскаля

```lua
local num_rows = tonumber(wf.vars.num_rows_n) or 1
local result   = _utils.array.new()
for i = 1, num_rows do
    local row = _utils.array.new()
    for j = 1, i do
        if j == 1 or j == i then
            table.insert(row, 1)
        else
            table.insert(row, result[i-1][j-1] + result[i-1][j])
        end
    end
    table.insert(result, row)
end
return result
```

---

## #121 Best Time to Buy and Sell Stock — максимальная прибыль

```lua
local prices  = wf.vars.prices
local min_p   = math.huge
local max_p   = 0
for _, v in ipairs(prices) do
    local p = tonumber(v) or 0
    if p < min_p then min_p = p end
    if p - min_p > max_p then max_p = p - min_p end
end
return max_p
```

---

## #136 Single Number — единственное неповторяющееся число (XOR)

```lua
local nums = wf.vars.nums
local xor  = 0
for _, v in ipairs(nums) do
    -- Lua XOR через сложение по модулю (LuaJ поддерживает bit через math нет)
    -- Используем таблицу частот как аналог XOR
    xor = xor + (tonumber(v) or 0)
end
-- Правильный подход через счётчик:
local count = {}
for _, v in ipairs(nums) do
    local k = tostring(v)
    count[k] = (count[k] or 0) + 1
end
for _, v in ipairs(nums) do
    if count[tostring(v)] == 1 then return v end
end
return nil
```

---

## #155 Min Stack — стек с поддержкой минимума за O(1)

```lua
-- Используем два параллельных стека: основной и стек минимумов
local ops = wf.vars.ops  -- [{op="push",val=3},{op="pop"},{op="getMin"},...]
local main_st = _utils.array.new()
local min_st  = _utils.array.new()
local results = _utils.array.new()

for _, op in ipairs(ops) do
    if op.op == "push" then
        local v = tonumber(op.val) or 0
        table.insert(main_st, v)
        if #min_st == 0 or v <= min_st[#min_st] then
            table.insert(min_st, v)
        end
    elseif op.op == "pop" then
        local v = main_st[#main_st]
        main_st[#main_st] = nil
        if v == min_st[#min_st] then min_st[#min_st] = nil end
    elseif op.op == "top" then
        table.insert(results, main_st[#main_st])
    elseif op.op == "getMin" then
        table.insert(results, min_st[#min_st])
    end
end
return results
```

---

## #169 Majority Element — элемент, встречающийся больше n/2 раз (Boyer-Moore)

```lua
local nums      = wf.vars.nums
local candidate = nil
local count     = 0
for _, v in ipairs(nums) do
    local num = tonumber(v) or 0
    if count == 0 then candidate = num end
    count = count + (candidate == num and 1 or -1)
end
return candidate
```

---

## #190 Reverse Bits — реверс 32 битов числа (через строку)

```lua
local n   = tonumber(wf.vars.n_n) or 0
-- Представить как 32-битную строку и перевернуть
local bits = {}
for i = 1, 32 do
    bits[i] = n % 2
    n = math.floor(n / 2)
end
-- bits[1] = LSB, bits[32] = MSB → reversed bits[32]=LSB
local result = 0
local power  = 1
for i = 32, 1, -1 do
    result = result + bits[i] * power
    power  = power * 2
end
return result
```

---

## #217 Contains Duplicate — есть ли повторяющиеся элементы

```lua
local nums = wf.vars.nums
local seen = {}
for _, v in ipairs(nums) do
    local k = tostring(v)
    if seen[k] then return true end
    seen[k] = true
end
return false
```

---

## #242 Valid Anagram — проверка анаграммы

```lua
local s = tostring(wf.vars.s_s)
local t = tostring(wf.vars.t_s)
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
```

---

## #268 Missing Number — отсутствующее число в диапазоне [0..n]

```lua
local nums     = wf.vars.nums
local n        = #nums
local expected = n * (n + 1) / 2
local actual   = 0
for _, v in ipairs(nums) do actual = actual + (tonumber(v) or 0) end
return expected - actual
```

---

## #344 Reverse String — реверс строки (массива символов)

```lua
local s  = wf.vars.s  -- массив символов
local lo, hi = 1, #s
while lo < hi do
    s[lo], s[hi] = s[hi], s[lo]
    lo = lo + 1; hi = hi - 1
end
return s
```

---

## #349 Intersection of Two Arrays — пересечение двух массивов

```lua
local nums1 = wf.vars.nums1
local nums2 = wf.vars.nums2
local set1  = {}
for _, v in ipairs(nums1) do set1[tostring(v)] = true end
local seen   = {}
local result = _utils.array.new()
for _, v in ipairs(nums2) do
    local k = tostring(v)
    if set1[k] and not seen[k] then
        seen[k] = true
        table.insert(result, v)
    end
end
return result
```

---

## #387 First Unique Character — первый уникальный символ в строке

```lua
local s      = tostring(wf.vars.s_s)
local counts = {}
for i = 1, #s do
    local ch = string.sub(s, i, i)
    counts[ch] = (counts[ch] or 0) + 1
end
for i = 1, #s do
    local ch = string.sub(s, i, i)
    if counts[ch] == 1 then return i - 1 end  -- 0-based индекс
end
return -1
```

---

## #412 Fizz Buzz

```lua
local n      = tonumber(wf.vars.n_n) or 1
local result = _utils.array.new()
for i = 1, n do
    if     i % 15 == 0 then table.insert(result, "FizzBuzz")
    elseif i %  3 == 0 then table.insert(result, "Fizz")
    elseif i %  5 == 0 then table.insert(result, "Buzz")
    else                     table.insert(result, tostring(i))
    end
end
return result
```

---

## #485 Max Consecutive Ones — максимальная серия единиц

```lua
local nums    = wf.vars.nums
local max_c   = 0
local current = 0
for _, v in ipairs(nums) do
    if tonumber(v) == 1 then
        current = current + 1
        if current > max_c then max_c = current end
    else
        current = 0
    end
end
return max_c
```

---

## #509 Fibonacci Number

```lua
local n = tonumber(wf.vars.n_n) or 0
if n <= 0 then return 0 end
if n == 1 then return 1 end
local a, b = 0, 1
for _ = 2, n do a, b = b, a + b end
return b
```

---

## #557 Reverse Words in a String III — реверс каждого слова

```lua
local s      = tostring(wf.vars.s_s)
local words  = _utils.array.new()
for w in string.gmatch(s, "%S+") do
    -- реверс слова
    local chars = {}
    for i = 1, #w do chars[i] = string.sub(w, i, i) end
    local lo, hi = 1, #chars
    while lo < hi do
        chars[lo], chars[hi] = chars[hi], chars[lo]
        lo = lo + 1; hi = hi - 1
    end
    table.insert(words, table.concat(chars))
end
return table.concat(words, " ")
```

---

## #977 Squares of a Sorted Array — квадраты отсортированного массива

```lua
local nums   = wf.vars.nums
local n      = #nums
local result = _utils.array.new()
for _ = 1, n do table.insert(result, 0) end
local lo, hi, k = 1, n, n
while lo <= hi do
    local a = (tonumber(nums[lo]) or 0)^2
    local b = (tonumber(nums[hi]) or 0)^2
    if a > b then
        result[k] = a; lo = lo + 1
    else
        result[k] = b; hi = hi - 1
    end
    k = k - 1
end
return result
```

---

## #1071 Greatest Common Divisor of Strings

```lua
local function gcd(a, b)
    while b ~= 0 do a, b = b, a % b end
    return a
end
local str1 = tostring(wf.vars.str1_s)
local str2 = tostring(wf.vars.str2_s)
-- GCD строк: если str1+str2 == str2+str1, GCD длина = gcd(#str1, #str2)
if str1 .. str2 ~= str2 .. str1 then return "" end
local g = gcd(#str1, #str2)
return string.sub(str1, 1, g)
```

---

## #1108 Defanging an IP Address — экранирование точек в IP

```lua
local address = tostring(wf.vars.address_s)
return (address:gsub("%.", "[.]"))
```

---

## #1431 Kids With the Greatest Number of Candies

```lua
local candies      = wf.vars.candies
local extra        = tonumber(wf.vars.extra_candies_n) or 0
local max_c        = 0
for _, v in ipairs(candies) do
    if (tonumber(v) or 0) > max_c then max_c = tonumber(v) end
end
local result = _utils.array.new()
for _, v in ipairs(candies) do
    table.insert(result, (tonumber(v) or 0) + extra >= max_c)
end
return result
```
