-- @source: patterns
-- @framework: general
-- @tags: stack, queue, deque, heap, priority_queue, set, graph, trie, lru, linked_list

-- ══════════════════════════════════════════════════════════════════════════════
-- STACK (LIFO)
-- ══════════════════════════════════════════════════════════════════════════════

local function stack_new()
    return { _data = _utils.array.new(), _size = 0 }
end
local function stack_push(s, v)
    s._size = s._size + 1
    s._data[s._size] = v
end
local function stack_pop(s)
    if s._size == 0 then return nil end
    local v = s._data[s._size]
    s._data[s._size] = nil
    s._size = s._size - 1
    return v
end
local function stack_peek(s)
    return s._data[s._size]
end
local function stack_empty(s)
    return s._size == 0
end
local function stack_size(s)
    return s._size
end

-- ══════════════════════════════════════════════════════════════════════════════
-- QUEUE (FIFO) — на основе двух указателей, O(1) amortized
-- ══════════════════════════════════════════════════════════════════════════════

local function queue_new()
    return { _data = {}, _head = 1, _tail = 0 }
end
local function queue_enqueue(q, v)
    q._tail = q._tail + 1
    q._data[q._tail] = v
end
local function queue_dequeue(q)
    if q._head > q._tail then return nil end
    local v = q._data[q._head]
    q._data[q._head] = nil
    q._head = q._head + 1
    return v
end
local function queue_peek(q)
    return q._data[q._head]
end
local function queue_empty(q)
    return q._head > q._tail
end
local function queue_size(q)
    return q._tail - q._head + 1
end

-- ══════════════════════════════════════════════════════════════════════════════
-- DEQUE (двусторонняя очередь)
-- ══════════════════════════════════════════════════════════════════════════════

local function deque_new()
    return { _data = {}, _head = 0, _tail = -1 }
end
local function deque_push_back(d, v)
    d._tail = d._tail + 1
    d._data[d._tail] = v
end
local function deque_push_front(d, v)
    d._head = d._head - 1
    d._data[d._head] = v
end
local function deque_pop_back(d)
    if d._head > d._tail then return nil end
    local v = d._data[d._tail]
    d._data[d._tail] = nil
    d._tail = d._tail - 1
    return v
end
local function deque_pop_front(d)
    if d._head > d._tail then return nil end
    local v = d._data[d._head]
    d._data[d._head] = nil
    d._head = d._head + 1
    return v
end
local function deque_front(d) return d._data[d._head] end
local function deque_back(d)  return d._data[d._tail] end
local function deque_empty(d) return d._head > d._tail end
local function deque_size(d)  return d._tail - d._head + 1 end

-- ══════════════════════════════════════════════════════════════════════════════
-- MIN-HEAP (приоритетная очередь, минимум наверху)
-- ══════════════════════════════════════════════════════════════════════════════
-- Используем бинарную кучу на массиве (1-based индексы).
-- cmp(a, b): true если a должен быть выше b (для min-heap: a < b)

local function heap_new(cmp)
    return { _data = {}, _size = 0, _cmp = cmp or function(a, b) return a < b end }
end

local function _heap_swap(h, i, j)
    h._data[i], h._data[j] = h._data[j], h._data[i]
end

local function _heap_up(h, i)
    while i > 1 do
        local p = math.floor(i / 2)
        if h._cmp(h._data[i], h._data[p]) then
            _heap_swap(h, i, p)
            i = p
        else
            break
        end
    end
end

local function _heap_down(h, i)
    local n = h._size
    while true do
        local left  = 2 * i
        local right = 2 * i + 1
        local best  = i
        if left  <= n and h._cmp(h._data[left],  h._data[best]) then best = left  end
        if right <= n and h._cmp(h._data[right], h._data[best]) then best = right end
        if best == i then break end
        _heap_swap(h, i, best)
        i = best
    end
end

local function heap_push(h, v)
    h._size = h._size + 1
    h._data[h._size] = v
    _heap_up(h, h._size)
end

local function heap_pop(h)
    if h._size == 0 then return nil end
    local top = h._data[1]
    h._data[1] = h._data[h._size]
    h._data[h._size] = nil
    h._size = h._size - 1
    if h._size > 0 then _heap_down(h, 1) end
    return top
end

local function heap_peek(h)
    return h._data[1]
end

local function heap_empty(h)
    return h._size == 0
end

-- Построение кучи из массива за O(n)
local function heap_build(arr, cmp)
    local h = heap_new(cmp)
    for _, v in ipairs(arr) do
        h._size = h._size + 1
        h._data[h._size] = v
    end
    for i = math.floor(h._size / 2), 1, -1 do
        _heap_down(h, i)
    end
    return h
end

-- heapsort: сортировка через кучу (возвращает новый отсортированный массив)
local function heapsort(arr, cmp)
    local h = heap_build(arr, cmp)
    local result = _utils.array.new()
    while not heap_empty(h) do
        table.insert(result, heap_pop(h))
    end
    return result
end

-- ══════════════════════════════════════════════════════════════════════════════
-- SET (множество) — на основе таблицы
-- ══════════════════════════════════════════════════════════════════════════════

local function set_new(arr)
    local s = {}
    if arr then
        for _, v in ipairs(arr) do s[v] = true end
    end
    return s
end
local function set_add(s, v)     s[v] = true end
local function set_remove(s, v)  s[v] = nil  end
local function set_has(s, v)     return s[v] == true end
local function set_size(s)
    local n = 0
    for _ in pairs(s) do n = n + 1 end
    return n
end
local function set_to_array(s)
    local result = _utils.array.new()
    for k in pairs(s) do table.insert(result, k) end
    return result
end
-- union: A ∪ B
local function set_union(a, b)
    local result = {}
    for k in pairs(a) do result[k] = true end
    for k in pairs(b) do result[k] = true end
    return result
end
-- intersection: A ∩ B
local function set_intersect(a, b)
    local result = {}
    for k in pairs(a) do
        if b[k] then result[k] = true end
    end
    return result
end
-- difference: A \ B
local function set_diff(a, b)
    local result = {}
    for k in pairs(a) do
        if not b[k] then result[k] = true end
    end
    return result
end
-- is_subset: A ⊆ B
local function set_is_subset(a, b)
    for k in pairs(a) do
        if not b[k] then return false end
    end
    return true
end

-- ══════════════════════════════════════════════════════════════════════════════
-- ГРАФ (adjacency list, взвешенный / невзвешенный)
-- ══════════════════════════════════════════════════════════════════════════════

-- graph_new: создать граф
-- directed=true для ориентированного, false для неориентированного
local function graph_new(directed)
    return { adj = {}, directed = directed ~= false }
end

local function graph_add_edge(g, u, v, w)
    w = w or 1
    if g.adj[u] == nil then g.adj[u] = _utils.array.new() end
    if g.adj[v] == nil then g.adj[v] = _utils.array.new() end
    table.insert(g.adj[u], { to = v, w = w })
    if not g.directed then
        table.insert(g.adj[v], { to = u, w = w })
    end
end

-- BFS: обход в ширину, возвращает порядок посещения
local function graph_bfs(g, start)
    local visited = {}
    local order   = _utils.array.new()
    local q       = queue_new()
    visited[start] = true
    queue_enqueue(q, start)
    while not queue_empty(q) do
        local node = queue_dequeue(q)
        table.insert(order, node)
        if g.adj[node] then
            for _, edge in ipairs(g.adj[node]) do
                if not visited[edge.to] then
                    visited[edge.to] = true
                    queue_enqueue(q, edge.to)
                end
            end
        end
    end
    return order
end

-- DFS итеративный: обход в глубину через стек
local function graph_dfs(g, start)
    local visited = {}
    local order   = _utils.array.new()
    local st      = stack_new()
    stack_push(st, start)
    while not stack_empty(st) do
        local node = stack_pop(st)
        if not visited[node] then
            visited[node] = true
            table.insert(order, node)
            if g.adj[node] then
                -- добавляем в обратном порядке для left-to-right DFS
                for i = #g.adj[node], 1, -1 do
                    local edge = g.adj[node][i]
                    if not visited[edge.to] then
                        stack_push(st, edge.to)
                    end
                end
            end
        end
    end
    return order
end

-- Dijkstra: кратчайшие пути от source (веса ≥ 0)
-- Возвращает {node → dist}, {node → prev}
local function graph_dijkstra(g, source)
    local dist = {}
    local prev = {}
    local INF  = math.huge

    -- Инициализация
    for u in pairs(g.adj) do dist[u] = INF end
    dist[source] = 0

    -- Min-heap: {dist, node}
    local pq = heap_new(function(a, b) return a[1] < b[1] end)
    heap_push(pq, {0, source})

    while not heap_empty(pq) do
        local top  = heap_pop(pq)
        local d, u = top[1], top[2]
        if d > (dist[u] or INF) then goto continue end
        if g.adj[u] then
            for _, edge in ipairs(g.adj[u]) do
                local nd = d + edge.w
                if nd < (dist[edge.to] or INF) then
                    dist[edge.to] = nd
                    prev[edge.to] = u
                    heap_push(pq, {nd, edge.to})
                end
            end
        end
        ::continue::
    end
    return dist, prev
end

-- Восстановить путь из prev-таблицы Dijkstra
local function graph_reconstruct_path(prev, target)
    local path = _utils.array.new()
    local cur  = target
    while cur ~= nil do
        table.insert(path, 1, cur)
        cur = prev[cur]
    end
    return path
end

-- Топологическая сортировка (DFS-based, только для DAG)
local function graph_topo_sort(g)
    local visited = {}
    local result  = _utils.array.new()

    local function dfs_visit(u, depth)
        if depth > 10000 then error("topo_sort: cycle or too deep") end
        visited[u] = "gray"  -- в процессе
        if g.adj[u] then
            for _, edge in ipairs(g.adj[u]) do
                if visited[edge.to] == "gray" then
                    error("topo_sort: cycle detected at " .. tostring(edge.to))
                end
                if not visited[edge.to] then
                    dfs_visit(edge.to, depth + 1)
                end
            end
        end
        visited[u] = "black"
        table.insert(result, 1, u)
    end

    for u in pairs(g.adj) do
        if not visited[u] then
            dfs_visit(u, 0)
        end
    end
    return result
end

-- ══════════════════════════════════════════════════════════════════════════════
-- TRIE (префиксное дерево) — для строк
-- ══════════════════════════════════════════════════════════════════════════════

local function trie_new()
    return { children = {}, is_end = false }
end

local function trie_insert(root, word)
    local node = root
    for i = 1, #word do
        local ch = string.sub(word, i, i)
        if node.children[ch] == nil then
            node.children[ch] = trie_new()
        end
        node = node.children[ch]
    end
    node.is_end = true
end

local function trie_search(root, word)
    local node = root
    for i = 1, #word do
        local ch = string.sub(word, i, i)
        if node.children[ch] == nil then return false end
        node = node.children[ch]
    end
    return node.is_end
end

local function trie_starts_with(root, prefix)
    local node = root
    for i = 1, #prefix do
        local ch = string.sub(prefix, i, i)
        if node.children[ch] == nil then return false end
        node = node.children[ch]
    end
    return true
end

-- Сбор всех слов из trie
local function trie_all_words(root, prefix, result, depth, max_depth)
    prefix    = prefix    or ""
    result    = result    or _utils.array.new()
    depth     = depth     or 0
    max_depth = max_depth or 100
    if depth > max_depth then return result end
    if root.is_end then table.insert(result, prefix) end
    for ch, child in pairs(root.children) do
        trie_all_words(child, prefix .. ch, result, depth + 1, max_depth)
    end
    return result
end

-- ══════════════════════════════════════════════════════════════════════════════
-- LRU CACHE
-- ══════════════════════════════════════════════════════════════════════════════
-- Реализация через двусвязный список + хэш-таблица

local function lru_new(capacity)
    -- Узел двусвязного списка
    local function _node(k, v)
        return { key = k, val = v, prev = nil, next = nil }
    end
    local cache = {
        _cap   = capacity,
        _size  = 0,
        _map   = {},      -- key → node
        _head  = _node(nil, nil),   -- sentinel head (MRU side)
        _tail  = _node(nil, nil),   -- sentinel tail (LRU side)
    }
    cache._head.next = cache._tail
    cache._tail.prev = cache._head

    -- Вставить узел сразу после head (MRU позиция)
    function cache:_insert_front(node)
        node.next           = self._head.next
        node.prev           = self._head
        self._head.next.prev = node
        self._head.next     = node
    end

    -- Удалить узел из двусвязного списка
    function cache:_remove(node)
        node.prev.next = node.next
        node.next.prev = node.prev
    end

    function cache:get(key)
        local node = self._map[key]
        if not node then return nil end
        self:_remove(node)
        self:_insert_front(node)
        return node.val
    end

    function cache:put(key, val)
        local node = self._map[key]
        if node then
            node.val = val
            self:_remove(node)
            self:_insert_front(node)
        else
            if self._size == self._cap then
                -- вытеснить LRU (узел перед tail)
                local lru_node = self._tail.prev
                self:_remove(lru_node)
                self._map[lru_node.key] = nil
                self._size = self._size - 1
            end
            local new_node = { key = key, val = val, prev = nil, next = nil }
            self._map[key] = new_node
            self:_insert_front(new_node)
            self._size = self._size + 1
        end
    end

    return cache
end

-- ══════════════════════════════════════════════════════════════════════════════
-- DISJOINT SET UNION (Union-Find) — для связных компонент
-- ══════════════════════════════════════════════════════════════════════════════

local function dsu_new(n)
    local parent = _utils.array.new()
    local rank   = _utils.array.new()
    for i = 1, n do parent[i] = i; rank[i] = 0 end
    return { parent = parent, rank = rank, components = n }
end

local function dsu_find(dsu, x)
    while dsu.parent[x] ~= x do
        -- path compression (two-pass)
        dsu.parent[x] = dsu.parent[dsu.parent[x]]
        x = dsu.parent[x]
    end
    return x
end

local function dsu_union(dsu, x, y)
    local px, py = dsu_find(dsu, x), dsu_find(dsu, y)
    if px == py then return false end
    if dsu.rank[px] < dsu.rank[py] then px, py = py, px end
    dsu.parent[py] = px
    if dsu.rank[px] == dsu.rank[py] then
        dsu.rank[px] = dsu.rank[px] + 1
    end
    dsu.components = dsu.components - 1
    return true
end

local function dsu_connected(dsu, x, y)
    return dsu_find(dsu, x) == dsu_find(dsu, y)
end
