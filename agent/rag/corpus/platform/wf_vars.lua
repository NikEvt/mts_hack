-- @source: platform
-- @framework: wf_vars
-- @tags: wf.vars, platform, variables, access, array, object

-- Прямое чтение переменной (строка)
local function read_string_var(name)
    return tostring(wf.vars[name] or "")
end

-- Прямое чтение числовой переменной
local function read_number_var(name)
    return tonumber(wf.vars[name]) or 0
end

-- Прочитать массив из wf.vars
local function read_array_var(name)
    local v = wf.vars[name]
    if type(v) ~= "table" then return {} end
    return v
end

-- Последний элемент массива из wf.vars
local function last_element(arr_var_name)
    local arr = wf.vars[arr_var_name]
    return arr[#arr]
end

-- Первый элемент массива
local function first_element(arr_var_name)
    return wf.vars[arr_var_name][1]
end

-- Пример: чтение нескольких связанных переменных
local function get_user_info()
    return {
        name  = tostring(wf.vars.user_name_s  or ""),
        email = tostring(wf.vars.user_email_s or ""),
        age   = tonumber(wf.vars.user_age_n)  or 0,
    }
end

-- Безопасное чтение поля объекта из wf.vars
local function safe_field(var_name, field, default)
    local obj = wf.vars[var_name]
    if type(obj) ~= "table" then return default end
    local v = obj[field]
    if v == nil then return default end
    return v
end

-- Нормализовать переменную к массиву (если это одиночный объект)
local function var_as_array(var_name)
    local v = wf.vars[var_name]
    if v == nil then return {} end
    if type(v) ~= "table" then return {v} end
    -- Проверяем: это массив или объект?
    if #v > 0 then return v end
    return {v}
end

-- Суффиксы переменных платформы:
-- _s  → string  (wf.vars.name_s)
-- _n  → number  (wf.vars.count_n)
-- _b  → boolean (wf.vars.flag_b)
-- _d  → date    (wf.vars.created_d)
-- без суффикса → объект или массив объектов
