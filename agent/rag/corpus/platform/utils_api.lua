-- @source: platform
-- @framework: utils_api
-- @tags: _utils, array, new, platform, api

-- _utils.array.new(): создать новый массив (используй вместо {} для возврата)
local function create_empty_array()
    return _utils.array.new()
end

-- Важно: возвращаемые массивы должны создаваться через _utils.array.new()
-- иначе платформа может не распознать тип

-- Фильтрация с возвратом _utils.array
local function filter_items(items, predicate)
    local result = _utils.array.new()
    for _, item in ipairs(items) do
        if predicate(item) then
            table.insert(result, item)
        end
    end
    return result
end

-- Маппинг с возвратом _utils.array
local function map_items(items, transform)
    local result = _utils.array.new()
    for _, item in ipairs(items) do
        table.insert(result, transform(item))
    end
    return result
end

-- Когда возвращать _utils.array.new() vs {}:
-- _utils.array.new() → когда результат должен быть массивом на платформе
-- {}                 → для промежуточных вычислений внутри скрипта

-- Пример правильного использования
local function get_active_users()
    local result = _utils.array.new()
    for _, user in ipairs(wf.vars.users) do
        if user.is_active == true then
            table.insert(result, user)
        end
    end
    return result
end

-- Пример: преобразование и сборка нового массива объектов
local function transform_orders()
    local result = _utils.array.new()
    for _, order in ipairs(wf.vars.orders) do
        table.insert(result, {
            id     = order.id,
            total  = tonumber(order.amount) * tonumber(order.qty),
            status = string.upper(tostring(order.status))
        })
    end
    return result
end
