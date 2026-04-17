package com.mts.luasandbox.service.runtime;

import org.luaj.vm2.Globals;
import org.luaj.vm2.LuaError;
import org.luaj.vm2.LuaFunction;
import org.luaj.vm2.LuaTable;
import org.luaj.vm2.LuaValue;
import org.luaj.vm2.Varargs;
import org.luaj.vm2.lib.OneArgFunction;
import org.luaj.vm2.lib.ZeroArgFunction;
import org.luaj.vm2.lib.jse.JsePlatform;
import org.springframework.stereotype.Component;

import java.util.ArrayList;
import java.util.List;
import java.util.Set;
import java.util.concurrent.atomic.AtomicBoolean;

@Component
public class WhitelistGlobalsBuilder {

    private static final int HOOK_INTERVAL = 100_000;

    private static final Set<String> ALLOWED_GLOBALS = Set.of(
            "_VERSION",
            "assert", "error", "ipairs", "next", "pairs", "pcall",
            "select", "tonumber", "tostring", "type",
            "rawequal", "rawget", "rawlen", "rawset",
            "setmetatable", "getmetatable",
            "math", "string", "table",
            "wf", "_utils"
    );

    public Globals build(AtomicBoolean timedOut) {
        Globals globals = JsePlatform.standardGlobals();
        installTimeoutHook(globals, timedOut);
        setupDomainGlobals(globals);
        pruneToAllowlist(globals);
        return globals;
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
        debugLib.get("sethook").call(hook, LuaValue.valueOf(""), LuaValue.valueOf(HOOK_INTERVAL));
    }

    private void setupDomainGlobals(Globals g) {
        LuaTable wf = new LuaTable();
        wf.set("vars", new LuaTable());
        wf.set("initVariables", new LuaTable());
        g.set("wf", wf);

        LuaTable utils = new LuaTable();
        LuaTable array = new LuaTable();
        array.set("new", new ZeroArgFunction() {
            @Override
            public LuaValue call() {
                return new LuaTable();
            }
        });
        array.set("markAsArray", new OneArgFunction() {
            @Override
            public LuaValue call(LuaValue arg) {
                return arg;
            }
        });
        utils.set("array", array);
        g.set("_utils", utils);
    }

    private void pruneToAllowlist(Globals globals) {
        List<LuaValue> keysToRemove = new ArrayList<>();
        LuaValue k = LuaValue.NIL;
        while (true) {
            Varargs next = globals.next(k);
            k = next.arg1();
            if (k.isnil()) break;

            if (k.isstring()) {
                String key = k.tojstring();
                if (!ALLOWED_GLOBALS.contains(key)) {
                    keysToRemove.add(k);
                }
            }
        }

        for (LuaValue key : keysToRemove) {
            globals.set(key, LuaValue.NIL);
        }
    }
}
