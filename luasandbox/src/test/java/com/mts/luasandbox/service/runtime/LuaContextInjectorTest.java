package com.mts.luasandbox.service.runtime;

import org.junit.jupiter.api.Test;
import org.luaj.vm2.Globals;
import org.luaj.vm2.LuaTable;
import org.luaj.vm2.lib.jse.JsePlatform;

import java.util.Map;

import static org.junit.jupiter.api.Assertions.assertEquals;

class LuaContextInjectorTest {

    private final LuaContextInjector injector = new LuaContextInjector(new LuaValueConverter());

    @Test
    void mergesVarsAndInitVariablesIntoWfTables() {
        Globals globals = JsePlatform.standardGlobals();
        LuaTable wf = new LuaTable();
        wf.set("vars", new LuaTable());
        wf.set("initVariables", new LuaTable());
        globals.set("wf", wf);

        injector.inject(globals, Map.of(
                "wf", Map.of(
                        "vars", Map.of("counter", 2),
                        "initVariables", Map.of("seed", 10)
                ),
                "variables", Map.of("batch", 3)
        ));

        assertEquals(2, globals.get("wf").get("vars").get("counter").toint());
        assertEquals(10, globals.get("wf").get("initVariables").get("seed").toint());
        assertEquals(3, globals.get("wf").get("initVariables").get("batch").toint());
    }
}
