-- LowCode Platform API reference stubs
-- Source: wf_api_docs
-- These are the canonical patterns for interacting with the LowCode runtime.
-- All scripts execute inside a LuaJ 5.2 sandbox.

-- ── wf.vars ─────────────────────────────────────────────────────────────────
-- wf.vars holds all workflow variables declared in the LowCode designer.
-- Access is direct field access — do NOT use JsonPath ($. syntax).

-- Read a scalar variable
local value = wf.vars.myVariable

-- Read a nested field
local city = wf.vars.address.city

-- Read an array element (1-indexed)
local first = wf.vars.emails[1]
local last  = wf.vars.emails[#wf.vars.emails]

-- Iterate over an array variable
for _, item in ipairs(wf.vars.items) do
    -- item is a Lua table; access fields directly
    local name = item.name
end

-- ── wf.initVariables ────────────────────────────────────────────────────────
-- wf.initVariables holds variables injected at runtime via the "variables"
-- input. Use wf.initVariables to read them; do NOT assign to wf.vars directly.

-- Read an initVariable
local threshold = wf.initVariables.threshold

-- ── _utils.array ────────────────────────────────────────────────────────────
-- _utils.array.new() creates an empty Lua table pre-marked as a JSON array.
-- Use this instead of {} when you need the serialiser to output [] not {}.

-- Create and populate a new array
local function buildArray()
    local arr = _utils.array.new()
    table.insert(arr, "first")
    table.insert(arr, "second")
    return arr
end

-- Mark an existing table as an array (no-op at runtime; signals serialiser)
local existing = {1, 2, 3}
_utils.array.markAsArray(existing)
return existing

-- ── Filter pattern ──────────────────────────────────────────────────────────
-- Standard pattern: filter array variable into a new array result.

local function filterByField(items, fieldName)
    local result = _utils.array.new()
    for _, item in ipairs(items) do
        if item[fieldName] ~= nil and item[fieldName] ~= "" then
            table.insert(result, item)
        end
    end
    return result
end

-- Usage:
-- return filterByField(wf.vars.parsedCsv, "Discount")

-- ── Increment / counter pattern ──────────────────────────────────────────────
-- Simply return the incremented value; LowCode stores the result back.

-- return wf.vars.try_count_n + 1

-- ── String operations (allowed) ──────────────────────────────────────────────
-- Allowed stdlib: math, string, table, pairs, ipairs,
--                 tonumber, tostring, type, pcall, error

local function trimString(s)
    return s:match("^%s*(.-)%s*$")
end

local function splitByComma(s)
    local parts = _utils.array.new()
    for part in s:gmatch("[^,]+") do
        table.insert(parts, trimString(part))
    end
    return parts
end

-- ── Date / time patterns ────────────────────────────────────────────────────
-- LuaJ 5.2: os.time() and os.date() are NOT available in sandbox.
-- Implement Unix timestamp arithmetic manually using string parsing.

-- Correct days-since-epoch: iterate years/months, handle leap years exactly.
local function days_since_epoch(year, month, day)
    local mdays = {31,28,31,30,31,30,31,31,30,31,30,31}
    local function is_leap(y) return (y%4==0 and y%100~=0) or y%400==0 end
    local days = 0
    for y = 1970, year - 1 do days = days + (is_leap(y) and 366 or 365) end
    for m = 1, month - 1 do
        days = days + mdays[m]
        if m == 2 and is_leap(year) then days = days + 1 end
    end
    return days + day - 1
end

-- ISO 8601 "YYYY-MM-DDTHH:MM:SS[.fff][+HH:MM|-HH:MM|Z]" → Unix timestamp
local function iso_to_unix(iso_str)
    local y, mo, d, h, mi, s, sign, oh, om =
        iso_str:match("(%d+)-(%d+)-(%d+)T(%d+):(%d+):(%d+)%.?%d*([+-])(%d+):(%d+)")
    if y then
        local total = days_since_epoch(tonumber(y),tonumber(mo),tonumber(d))*86400
            + tonumber(h)*3600 + tonumber(mi)*60 + tonumber(s)
        local offset = tonumber(oh)*3600 + tonumber(om)*60
        return sign == "+" and total - offset or total + offset
    end
    -- fallback: no timezone (treat as UTC)
    y,mo,d,h,mi,s = iso_str:match("(%d+)-(%d+)-(%d+)T(%d+):(%d+):(%d+)")
    if not y then return nil end
    return days_since_epoch(tonumber(y),tonumber(mo),tonumber(d))*86400
        + tonumber(h)*3600 + tonumber(mi)*60 + tonumber(s)
end

-- ── Error handling ──────────────────────────────────────────────────────────
-- Use pcall for safe execution of potentially failing operations.

local function safeDivide(a, b)
    if b == 0 then
        error("division by zero")
    end
    return a / b
end

local ok, result = pcall(safeDivide, wf.vars.numerator, wf.vars.denominator)
if ok then
    return result
else
    return 0
end
