-- @source: patterns
-- @framework: general
-- @tags: mapper, transform, csv, kv, flatten, unflatten, pivot, reshape, html, xml, json, table

-- ── CSV строка → массив объектов ────────────────────────────────────────────

-- parse_csv: CSV-строка с заголовком → массив таблиц {field→value}
-- Первая строка — заголовки, остальные — данные
local function parse_csv(csv_str)
    local result = _utils.array.new()
    local lines  = _utils.array.new()
    for line in string.gmatch(csv_str .. "\n", "([^\n]*)\n") do
        if line ~= "" then table.insert(lines, line) end
    end
    if #lines < 2 then return result end

    -- Парсинг строки CSV без кавычек
    local function parse_line(line)
        local fields = _utils.array.new()
        for field in string.gmatch(line .. ",", "([^,]*),") do
            -- trim пробелов
            table.insert(fields, field:match("^%s*(.-)%s*$"))
        end
        return fields
    end

    local headers = parse_line(lines[1])
    for i = 2, #lines do
        local values = parse_line(lines[i])
        local row = {}
        for j, h in ipairs(headers) do
            row[h] = values[j] or ""
        end
        table.insert(result, row)
    end
    return result
end

-- csv_to_matrix: CSV без заголовка → двумерный массив строк
local function csv_to_matrix(csv_str)
    local result = _utils.array.new()
    for line in string.gmatch(csv_str .. "\n", "([^\n]*)\n") do
        if line ~= "" then
            local row = _utils.array.new()
            for field in string.gmatch(line .. ",", "([^,]*),") do
                table.insert(row, field:match("^%s*(.-)%s*$"))
            end
            table.insert(result, row)
        end
    end
    return result
end

-- objects_to_csv: массив объектов → CSV-строка (заголовки из первого объекта)
local function objects_to_csv(arr)
    if #arr == 0 then return "" end
    -- собрать все ключи из первого объекта
    local headers = _utils.array.new()
    for k in pairs(arr[1]) do table.insert(headers, k) end
    table.sort(headers)
    local lines = _utils.array.new()
    table.insert(lines, table.concat(headers, ","))
    for _, obj in ipairs(arr) do
        local row = _utils.array.new()
        for _, h in ipairs(headers) do
            table.insert(row, tostring(obj[h] ~= nil and obj[h] or ""))
        end
        table.insert(lines, table.concat(row, ","))
    end
    return table.concat(lines, "\n")
end

-- ── Key=Value строка ↔ таблица ───────────────────────────────────────────────

-- parse_kv: "key1=val1&key2=val2" → {key1="val1", key2="val2"}
local function parse_kv(str, pair_sep, kv_sep)
    pair_sep = pair_sep or "&"
    kv_sep   = kv_sep   or "="
    local result = {}
    for pair in string.gmatch(str, "([^" .. pair_sep .. "]+)") do
        local k, v = string.match(pair, "([^" .. kv_sep .. "]+)" .. kv_sep .. "(.*)")
        if k then result[k:match("^%s*(.-)%s*$")] = v and v:match("^%s*(.-)%s*$") or "" end
    end
    return result
end

-- kv_to_string: {key1="val1"} → "key1=val1&key2=val2"
local function kv_to_string(t, pair_sep, kv_sep)
    pair_sep = pair_sep or "&"
    kv_sep   = kv_sep   or "="
    local parts = _utils.array.new()
    local keys  = _utils.array.new()
    for k in pairs(t) do table.insert(keys, k) end
    table.sort(keys)
    for _, k in ipairs(keys) do
        table.insert(parts, tostring(k) .. kv_sep .. tostring(t[k]))
    end
    return table.concat(parts, pair_sep)
end

-- ── Вложенная таблица ↔ плоская (dot-notation) ──────────────────────────────

-- flatten_keys: {a={b={c=1}}} → {"a.b.c"=1}
local function flatten_keys(t, prefix, result, depth, max_depth)
    result    = result    or {}
    prefix    = prefix    or ""
    depth     = depth     or 0
    max_depth = max_depth or 10
    if depth > max_depth then error("flatten_keys: max depth exceeded") end
    for k, v in pairs(t) do
        local key = prefix == "" and tostring(k) or (prefix .. "." .. tostring(k))
        if type(v) == "table" then
            flatten_keys(v, key, result, depth + 1, max_depth)
        else
            result[key] = v
        end
    end
    return result
end

-- unflatten_keys: {"a.b.c"=1} → {a={b={c=1}}}
local function unflatten_keys(flat)
    local result = {}
    for dotted_key, val in pairs(flat) do
        local parts = _utils.array.new()
        for seg in string.gmatch(tostring(dotted_key), "[^%.]+") do
            table.insert(parts, seg)
        end
        local node = result
        for i = 1, #parts - 1 do
            local seg = parts[i]
            if type(node[seg]) ~= "table" then node[seg] = {} end
            node = node[seg]
        end
        node[parts[#parts]] = val
    end
    return result
end

-- ── Переименование ключей объекта ───────────────────────────────────────────

-- rename_keys: переименовать поля объекта по маппингу {old→new}
local function rename_keys(obj, mapping)
    local result = {}
    for k, v in pairs(obj) do
        local new_key = mapping[k] or k
        result[new_key] = v
    end
    return result
end

-- rename_keys_array: применить rename_keys к каждому элементу массива
local function rename_keys_array(arr, mapping)
    local result = _utils.array.new()
    for _, obj in ipairs(arr) do
        table.insert(result, rename_keys(obj, mapping))
    end
    return result
end

-- ── Выбор подмножества полей ────────────────────────────────────────────────

-- pick: оставить только указанные поля объекта
local function pick(obj, fields)
    local result = {}
    for _, f in ipairs(fields) do
        if obj[f] ~= nil then result[f] = obj[f] end
    end
    return result
end

-- omit: исключить указанные поля объекта
local function omit(obj, fields)
    local skip = {}
    for _, f in ipairs(fields) do skip[f] = true end
    local result = {}
    for k, v in pairs(obj) do
        if not skip[k] then result[k] = v end
    end
    return result
end

-- pick_array / omit_array: применить к каждому элементу массива
local function pick_array(arr, fields)
    local result = _utils.array.new()
    for _, obj in ipairs(arr) do table.insert(result, pick(obj, fields)) end
    return result
end

local function omit_array(arr, fields)
    local result = _utils.array.new()
    for _, obj in ipairs(arr) do table.insert(result, omit(obj, fields)) end
    return result
end

-- ── Transpose: массив объектов ↔ объект массивов ────────────────────────────

-- transpose_to_columns: [{a=1,b=2},{a=3,b=4}] → {a=[1,3], b=[2,4]}
local function transpose_to_columns(arr)
    local result = {}
    for _, obj in ipairs(arr) do
        for k, v in pairs(obj) do
            if result[k] == nil then result[k] = _utils.array.new() end
            table.insert(result[k], v)
        end
    end
    return result
end

-- transpose_to_rows: {a=[1,3], b=[2,4]} → [{a=1,b=2},{a=3,b=4}]
local function transpose_to_rows(cols)
    local result = _utils.array.new()
    local n = 0
    for _, arr in pairs(cols) do
        if #arr > n then n = #arr end
    end
    for i = 1, n do
        local row = {}
        for k, arr in pairs(cols) do row[k] = arr[i] end
        table.insert(result, row)
    end
    return result
end

-- ── Pivot table (сводная таблица) ───────────────────────────────────────────

-- pivot: [{row="A", col="x", val=1}, ...] → {A={x=1, ...}, ...}
local function pivot(arr, row_field, col_field, val_field)
    local result = {}
    for _, item in ipairs(arr) do
        local r = tostring(item[row_field])
        local c = tostring(item[col_field])
        if result[r] == nil then result[r] = {} end
        result[r][c] = item[val_field]
    end
    return result
end

-- ── Два массива → объект (zip_to_map) ──────────────────────────────────────

-- zip_to_map: keys=["a","b"], values=[1,2] → {a=1, b=2}
local function zip_to_map(keys, values)
    local result = {}
    for i, k in ipairs(keys) do
        result[tostring(k)] = values[i]
    end
    return result
end

-- map_to_arrays: {a=1,b=2} → keys=["a","b"], values=[1,2]
local function map_to_arrays(t)
    local keys   = _utils.array.new()
    local values = _utils.array.new()
    local sorted = _utils.array.new()
    for k in pairs(t) do table.insert(sorted, k) end
    table.sort(sorted, function(a, b) return tostring(a) < tostring(b) end)
    for _, k in ipairs(sorted) do
        table.insert(keys, k)
        table.insert(values, t[k])
    end
    return keys, values
end

-- ── HTML/XML тег-строка → таблица атрибутов ────────────────────────────────

-- parse_html_attrs: разобрать строку атрибутов HTML-тега
-- Например: 'class="foo bar" id="x" disabled'
local function parse_html_attrs(attr_str)
    local result = {}
    -- атрибуты с двойными кавычками
    for k, v in string.gmatch(attr_str, '(%a[%w%-]*)%s*=%s*"([^"]*)"') do
        result[k] = v
    end
    -- атрибуты с одинарными кавычками
    for k, v in string.gmatch(attr_str, "(%a[%w%-]*)%s*=%s*'([^']*)'") do
        if result[k] == nil then result[k] = v end
    end
    -- булевые атрибуты (без значения)
    for k in string.gmatch(attr_str, "(%a[%w%-]*)%s*[^=]") do
        if result[k] == nil then result[k] = true end
    end
    return result
end

-- simple_xml_to_table: парсинг плоского XML (без вложенности)
-- <item id="1"><name>Foo</name><price>9.99</price></item>
local function parse_xml_record(xml_str)
    local result = {}
    -- Извлечение содержимого тегов
    for tag, content in string.gmatch(xml_str, "<(%w+)[^>]*>([^<]*)</%1>") do
        result[tag] = content:match("^%s*(.-)%s*$")
    end
    -- Атрибуты корневого тега
    local root_attrs = xml_str:match("^%s*<(%w+)(.-)>")
    if root_attrs then
        local attrs = parse_html_attrs(root_attrs)
        for k, v in pairs(attrs) do
            if result[k] == nil then result[k] = v end
        end
    end
    return result
end

-- ── Глубокое копирование таблицы ────────────────────────────────────────────

local function deep_copy(t, depth, max_depth)
    depth     = depth     or 0
    max_depth = max_depth or 20
    if depth > max_depth then error("deep_copy: max depth exceeded") end
    if type(t) ~= "table" then return t end
    local copy = {}
    for k, v in pairs(t) do
        copy[deep_copy(k, depth + 1, max_depth)] = deep_copy(v, depth + 1, max_depth)
    end
    return setmetatable(copy, getmetatable(t))
end

-- ── Глубокое слияние двух таблиц ────────────────────────────────────────────

local function deep_merge(base, override, depth, max_depth)
    depth     = depth     or 0
    max_depth = max_depth or 20
    if depth > max_depth then error("deep_merge: max depth exceeded") end
    local result = {}
    for k, v in pairs(base) do result[k] = v end
    for k, v in pairs(override) do
        if type(v) == "table" and type(result[k]) == "table" then
            result[k] = deep_merge(result[k], v, depth + 1, max_depth)
        else
            result[k] = v
        end
    end
    return result
end

-- ── Простая сериализация таблицы в строку (для дебага) ──────────────────────

local function serialize(val, depth, max_depth)
    depth     = depth     or 0
    max_depth = max_depth or 6
    if depth > max_depth then return '"..."' end
    local t = type(val)
    if t == "nil"     then return "nil"
    elseif t == "boolean" then return tostring(val)
    elseif t == "number"  then return tostring(val)
    elseif t == "string"  then
        return '"' .. val:gsub('"', '\\"'):gsub("\n", "\\n") .. '"'
    elseif t == "table" then
        local parts = _utils.array.new()
        -- проверка — массив или словарь
        local is_arr = true
        local max_i  = 0
        for k in pairs(val) do
            if type(k) ~= "number" or k < 1 or math.floor(k) ~= k then
                is_arr = false; break
            end
            if k > max_i then max_i = k end
        end
        if is_arr and max_i == #val then
            for _, v in ipairs(val) do
                table.insert(parts, serialize(v, depth + 1, max_depth))
            end
            return "[" .. table.concat(parts, ", ") .. "]"
        else
            local keys = _utils.array.new()
            for k in pairs(val) do table.insert(keys, k) end
            table.sort(keys, function(a, b) return tostring(a) < tostring(b) end)
            for _, k in ipairs(keys) do
                table.insert(parts, tostring(k) .. ": " .. serialize(val[k], depth + 1, max_depth))
            end
            return "{" .. table.concat(parts, ", ") .. "}"
        end
    else
        return '"[' .. t .. ']"'
    end
end

-- ── Нормализация/приведение типов массива объектов ─────────────────────────

-- cast_fields: привести поля объектов к заданным типам
-- schema = {age="number", active="boolean", name="string"}
local function cast_fields(obj, schema)
    local result = {}
    for k, v in pairs(obj) do result[k] = v end
    for field, ftype in pairs(schema) do
        local v = result[field]
        if v ~= nil then
            if ftype == "number" then
                result[field] = tonumber(v) or 0
            elseif ftype == "boolean" then
                if v == "true" or v == "1" or v == true then
                    result[field] = true
                elseif v == "false" or v == "0" or v == false then
                    result[field] = false
                else
                    result[field] = v ~= nil and v ~= "" and v ~= 0
                end
            else
                result[field] = tostring(v)
            end
        end
    end
    return result
end

local function cast_fields_array(arr, schema)
    local result = _utils.array.new()
    for _, obj in ipairs(arr) do
        table.insert(result, cast_fields(obj, schema))
    end
    return result
end

-- ── URL query-string → таблица / обратно ────────────────────────────────────

-- parse_query: "a=1&b=hello%20world" → {a="1", b="hello world"}
local function url_decode(s)
    return s:gsub("%%(%x%x)", function(h) return string.char(tonumber(h, 16)) end)
              :gsub("+", " ")
end

local function parse_query(qs)
    local result = {}
    if not qs then return result end
    for pair in string.gmatch(qs, "[^&]+") do
        local k, v = pair:match("([^=]*)=?(.*)")
        if k and k ~= "" then
            result[url_decode(k)] = url_decode(v or "")
        end
    end
    return result
end

-- ── Инвертировать словарь (swap keys/values) ────────────────────────────────

local function invert(t)
    local result = {}
    for k, v in pairs(t) do
        result[tostring(v)] = k
    end
    return result
end

-- ── Группировка с агрегацией ────────────────────────────────────────────────

-- group_aggregate: группировать по полю, агрегировать числовое поле
-- agg_fn: "sum", "count", "avg", "min", "max"
local function group_aggregate(arr, group_field, value_field, agg_fn)
    local groups = {}
    for _, item in ipairs(arr) do
        local gk  = tostring(item[group_field])
        local val = tonumber(item[value_field]) or 0
        if groups[gk] == nil then
            groups[gk] = { sum = 0, count = 0, min = math.huge, max = -math.huge }
        end
        local g = groups[gk]
        g.sum   = g.sum + val
        g.count = g.count + 1
        if val < g.min then g.min = val end
        if val > g.max then g.max = val end
    end
    local result = {}
    for gk, g in pairs(groups) do
        local agg
        if     agg_fn == "sum"   then agg = g.sum
        elseif agg_fn == "count" then agg = g.count
        elseif agg_fn == "avg"   then agg = g.count > 0 and (g.sum / g.count) or 0
        elseif agg_fn == "min"   then agg = g.min
        elseif agg_fn == "max"   then agg = g.max
        else                          agg = g.sum
        end
        result[gk] = agg
    end
    return result
end
