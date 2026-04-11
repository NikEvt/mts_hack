package com.mts.luasandbox.service;

import com.mts.luasandbox.dto.ErrorDetail;
import com.mts.luasandbox.dto.ExecuteRequest;
import com.mts.luasandbox.dto.ExecuteResponse;
import com.mts.luasandbox.dto.ValidateRequest;
import com.mts.luasandbox.dto.ValidateResponse;
import lombok.extern.slf4j.Slf4j;
import org.luaj.vm2.Globals;
import org.luaj.vm2.LuaError;
import org.luaj.vm2.LuaFunction;
import org.luaj.vm2.LuaTable;
import org.luaj.vm2.LuaValue;
import org.luaj.vm2.Varargs;
import org.luaj.vm2.lib.OneArgFunction;
import org.luaj.vm2.lib.ZeroArgFunction;
import org.luaj.vm2.lib.jse.JsePlatform;
import org.springframework.stereotype.Service;

import java.io.StringReader;
import java.util.List;
import java.util.Map;
import java.util.concurrent.ExecutionException;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.TimeoutException;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

@Slf4j
@Service
public class LuaExecutorService {

    private static final long DEFAULT_TIMEOUT_MS = 5000L;
    private static final int HOOK_INTERVAL = 100_000; // check every 100K instructions
    private static final Pattern LINE_PATTERN = Pattern.compile(":(\\d+):");

    private final ExecutorService threadPool = Executors.newCachedThreadPool();

    // -------------------------------------------------------------------------
    // Public API
    // -------------------------------------------------------------------------

    public ExecuteResponse execute(ExecuteRequest request) {
        long timeoutMs = request.getTimeoutMs() != null ? request.getTimeoutMs() : DEFAULT_TIMEOUT_MS;
        AtomicBoolean timedOut = new AtomicBoolean(false);

        Future<ExecuteResponse> future = threadPool.submit(
                () -> runLua(request.getCode(), request.getContext(), timedOut));

        try {
            return future.get(timeoutMs, TimeUnit.MILLISECONDS);
        } catch (TimeoutException e) {
            timedOut.set(true);
            future.cancel(true);
            return ExecuteResponse.builder()
                    .success(false)
                    .stdout("")
                    .error(ErrorDetail.builder()
                            .type("timeout")
                            .message("Execution timed out after " + timeoutMs + " ms")
                            .build())
                    .build();
        } catch (ExecutionException e) {
            String msg = e.getCause() != null ? e.getCause().getMessage() : "unknown error";
            return ExecuteResponse.builder()
                    .success(false)
                    .stdout("")
                    .error(ErrorDetail.builder()
                            .type("runtime")
                            .message(msg)
                            .build())
                    .build();
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
            return ExecuteResponse.builder()
                    .success(false)
                    .stdout("")
                    .error(ErrorDetail.builder()
                            .type("runtime")
                            .message("Execution interrupted")
                            .build())
                    .build();
        }
    }

    public ValidateResponse validate(ValidateRequest request) {
        Globals globals = JsePlatform.standardGlobals();
        try {
            globals.load(new StringReader(request.getCode()), "chunk");
            return ValidateResponse.builder().valid(true).build();
        } catch (LuaError e) {
            String raw = e.getMessage();
            return ValidateResponse.builder()
                    .valid(false)
                    .error(ErrorDetail.builder()
                            .type("syntax")
                            .message(extractMessage(raw))
                            .line(extractLine(raw))
                            .build())
                    .build();
        }
    }

    // -------------------------------------------------------------------------
    // Lua execution
    // -------------------------------------------------------------------------

    private ExecuteResponse runLua(String code, Map<String, Object> context, AtomicBoolean timedOut) {
        Globals globals = buildSandbox(timedOut);

        if (context != null) {
            injectContext(globals, context);
        }

        // Compile
        LuaValue chunk;
        try {
            chunk = globals.load(new StringReader(code), "chunk");
        } catch (LuaError e) {
            String raw = e.getMessage();
            return ExecuteResponse.builder()
                    .success(false)
                    .stdout("")
                    .error(ErrorDetail.builder()
                            .type("syntax")
                            .message(extractMessage(raw))
                            .line(extractLine(raw))
                            .build())
                    .build();
        }

        // Execute
        try {
            Varargs results = chunk.invoke(LuaValue.NONE);
            return ExecuteResponse.builder()
                    .success(true)
                    .stdout(varargsToString(results))
                    .error(null)
                    .build();
        } catch (LuaError e) {
            String raw = e.getMessage();
            String type = classifyRuntimeError(raw, timedOut);
            return ExecuteResponse.builder()
                    .success(false)
                    .stdout("")
                    .error(ErrorDetail.builder()
                            .type(type)
                            .message(extractMessage(raw))
                            .line(extractLine(raw))
                            .build())
                    .build();
        }
    }

    // -------------------------------------------------------------------------
    // Sandbox construction
    // -------------------------------------------------------------------------

    private Globals buildSandbox(AtomicBoolean timedOut) {
        Globals g = JsePlatform.standardGlobals();

        // Remove dangerous globals
        g.set("io", LuaValue.NIL);
        g.set("os", LuaValue.NIL);
        g.set("package", LuaValue.NIL);
        g.set("dofile", LuaValue.NIL);
        g.set("loadfile", LuaValue.NIL);

        // Wrap require to throw sandbox_violation
        g.set("require", new OneArgFunction() {
            @Override
            public LuaValue call(LuaValue arg) {
                throw new LuaError("sandbox_violation: require is not allowed");
            }
        });

        installTimeoutHook(g, timedOut);
        setupWf(g);
        setupUtils(g);

        return g;
    }

    private void installTimeoutHook(Globals g, AtomicBoolean timedOut) {
        LuaValue debugLib = g.get("debug");
        if (debugLib.isnil()) return;

        LuaFunction hook = new OneArgFunction() {
            @Override
            public LuaValue call(LuaValue event) {
                if (timedOut.get() || Thread.currentThread().isInterrupted()) {
                    throw new LuaError("timeout: execution time limit exceeded");
                }
                return LuaValue.NIL;
            }
        };
        // sethook(f, mask, count) — count-based hook, no event filtering
        debugLib.get("sethook").call(hook, LuaValue.valueOf(""), LuaValue.valueOf(HOOK_INTERVAL));
    }

    // -------------------------------------------------------------------------
    // LowCode environment: wf
    // -------------------------------------------------------------------------

    private void setupWf(Globals g) {
        LuaTable wf = new LuaTable();
        LuaTable vars = new LuaTable();
        wf.set("vars", vars);

        // wf.initVariables(defaults) — sets vars from defaults table if not already set
        wf.set("initVariables", new OneArgFunction() {
            @Override
            public LuaValue call(LuaValue defaults) {
                if (!defaults.istable()) return LuaValue.NIL;
                LuaTable dt = defaults.checktable();
                LuaValue k = LuaValue.NIL;
                while (true) {
                    Varargs next = dt.next(k);
                    k = next.arg1();
                    if (k.isnil()) break;
                    LuaValue v = next.arg(2);
                    if (vars.get(k).isnil()) {
                        vars.set(k, v);
                    }
                }
                return LuaValue.NIL;
            }
        });

        g.set("wf", wf);
    }

    // -------------------------------------------------------------------------
    // LowCode environment: _utils
    // -------------------------------------------------------------------------

    private void setupUtils(Globals g) {
        LuaTable utils = new LuaTable();
        LuaTable array = new LuaTable();

        // _utils.array.new() → empty table
        array.set("new", new ZeroArgFunction() {
            @Override
            public LuaValue call() {
                return new LuaTable();
            }
        });

        // _utils.array.markAsArray(t) → returns t unchanged (marking is a no-op here)
        array.set("markAsArray", new OneArgFunction() {
            @Override
            public LuaValue call(LuaValue arg) {
                return arg;
            }
        });

        utils.set("array", array);
        g.set("_utils", utils);
    }

    // -------------------------------------------------------------------------
    // Context injection
    // -------------------------------------------------------------------------

    private void injectContext(Globals g, Map<String, Object> context) {
        for (Map.Entry<String, Object> entry : context.entrySet()) {
            if ("wf".equals(entry.getKey()) && entry.getValue() instanceof Map) {
                mergeWfContext(g, castToMap(entry.getValue()));
            } else {
                g.set(entry.getKey(), javaToLua(entry.getValue()));
            }
        }
    }

    /**
     * Merges context.wf into the pre-built wf table so that initVariables / other
     * wf functions are preserved.
     */
    private void mergeWfContext(Globals g, Map<String, Object> wfMap) {
        LuaValue wfVal = g.get("wf");
        LuaTable wf = wfVal.istable() ? wfVal.checktable() : new LuaTable();

        for (Map.Entry<String, Object> entry : wfMap.entrySet()) {
            if ("vars".equals(entry.getKey()) && entry.getValue() instanceof Map) {
                LuaValue varsVal = wf.get("vars");
                LuaTable vars = varsVal.istable() ? varsVal.checktable() : new LuaTable();
                for (Map.Entry<String, Object> ve : castToMap(entry.getValue()).entrySet()) {
                    vars.set(ve.getKey(), javaToLua(ve.getValue()));
                }
                wf.set("vars", vars);
            } else {
                wf.set(entry.getKey(), javaToLua(entry.getValue()));
            }
        }

        g.set("wf", wf);
    }

    // -------------------------------------------------------------------------
    // Java → Lua
    // -------------------------------------------------------------------------

    private LuaValue javaToLua(Object v) {
        switch (v) {
            case null -> {
                return LuaValue.NIL;
            }
            case String s -> {
                return LuaValue.valueOf(s);
            }
            case Boolean b -> {
                return LuaValue.valueOf(b);
            }
            case Integer integer -> {
                return LuaValue.valueOf(integer);
            }
            case Long l -> {
                return LuaValue.valueOf((double) l);
            }
            case Double aDouble -> {
                return LuaValue.valueOf(aDouble);
            }
            case Float aFloat -> {
                return LuaValue.valueOf(aFloat.doubleValue());
            }
            case List list -> {
                LuaTable t = new LuaTable();
                for (int i = 0; i < list.size(); i++) {
                    t.set(i + 1, javaToLua(list.get(i)));
                }
                return t;
            }
            case Map map -> {
                LuaTable t = new LuaTable();
                for (Object e : map.entrySet()) {
                    t.set(javaToLua(e), javaToLua(e));
                }
                return t;
            }
            default -> {
            }
        }
        return LuaValue.valueOf(v.toString());
    }

    // -------------------------------------------------------------------------
    // Lua → String (for stdout)
    // -------------------------------------------------------------------------

    private String varargsToString(Varargs va) {
        int n = va.narg();
        if (n == 0) return "";
        if (n == 1) return luaToString(va.arg1());
        StringBuilder sb = new StringBuilder();
        for (int i = 1; i <= n; i++) {
            if (i > 1) sb.append('\t');
            sb.append(luaToString(va.arg(i)));
        }
        return sb.toString();
    }

    private String luaToString(LuaValue v) {
        if (v == null || v.isnil()) return "";
        if (v.isstring()) return v.tojstring();
        if (v.isnumber()) return v.tojstring();
        if (v.isboolean()) return v.toboolean() ? "true" : "false";
        if (v.istable()) return tableToJson(v.checktable());
        return v.tojstring();
    }

    private String tableToJson(LuaTable t) {
        // Decide array vs object by checking if table has consecutive integer keys from 1
        int len = t.length();
        boolean isArray = len > 0;
        if (!isArray) {
            // May still be an empty array-like table — check for any key
            isArray = t.next(LuaValue.NIL).arg1().isnil();
        }

        if (isArray) {
            StringBuilder sb = new StringBuilder("[");
            for (int i = 1; i <= len; i++) {
                if (i > 1) sb.append(',');
                sb.append(valueToJson(t.get(i)));
            }
            sb.append(']');
            return sb.toString();
        } else {
            StringBuilder sb = new StringBuilder("{");
            boolean first = true;
            LuaValue k = LuaValue.NIL;
            while (true) {
                Varargs next = t.next(k);
                k = next.arg1();
                if (k.isnil()) break;
                LuaValue v = next.arg(2);
                if (!first) sb.append(',');
                first = false;
                sb.append('"').append(escape(k.tojstring())).append("\":");
                sb.append(valueToJson(v));
            }
            sb.append('}');
            return sb.toString();
        }
    }

    private String valueToJson(LuaValue v) {
        if (v.isnil()) return "null";
        if (v.isboolean()) return v.toboolean() ? "true" : "false";
        if (v.isnumber()) return v.tojstring();
        if (v.isstring()) return '"' + escape(v.tojstring()) + '"';
        if (v.istable()) return tableToJson(v.checktable());
        return '"' + escape(v.tojstring()) + '"';
    }

    private String escape(String s) {
        return s.replace("\\", "\\\\").replace("\"", "\\\"")
                .replace("\n", "\\n").replace("\r", "\\r").replace("\t", "\\t");
    }

    // -------------------------------------------------------------------------
    // Error helpers
    // -------------------------------------------------------------------------

    private String classifyRuntimeError(String msg, AtomicBoolean timedOut) {
        if (timedOut.get()) return "timeout";
        if (msg != null && msg.contains("timeout")) return "timeout";
        if (msg != null && msg.contains("sandbox_violation")) return "sandbox_violation";
        return "runtime";
    }

    /**
     * Strips the LuaJ "[string \"chunk\"]:N: " prefix and returns just the message.
     * Example raw: [string "chunk"]:3: attempt to call nil
     */
    private String extractMessage(String raw) {
        if (raw == null) return "unknown error";
        // Remove "[string ...]:N: " prefix produced by LuaJ
        String stripped = raw.replaceFirst("^\\[.*?]:\\d+:\\s*", "");
        return stripped.isEmpty() ? raw : stripped;
    }

    private Integer extractLine(String raw) {
        if (raw == null) return null;
        Matcher m = LINE_PATTERN.matcher(raw);
        if (m.find()) {
            try {
                return Integer.parseInt(m.group(1));
            } catch (NumberFormatException ignored) {
            }
        }
        return null;
    }

    @SuppressWarnings("unchecked")
    private Map<String, Object> castToMap(Object o) {
        return (Map<String, Object>) o;
    }
}
