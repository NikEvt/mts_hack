package com.mts.luasandbox.service.runtime;

import org.luaj.vm2.Globals;
import org.luaj.vm2.LuaTable;
import org.luaj.vm2.LuaValue;
import org.springframework.stereotype.Component;

import java.util.Map;

@Component
public class LuaContextInjector {

    private final LuaValueConverter converter;

    public LuaContextInjector(LuaValueConverter converter) {
        this.converter = converter;
    }

    public void inject(Globals globals, Map<String, Object> context) {
        if (context == null || context.isEmpty()) {
            return;
        }

        LuaTable wf = ensureWfTable(globals);
        LuaTable vars = ensureTableField(wf, "vars");
        LuaTable initVariables = ensureTableField(wf, "initVariables");

        for (Map.Entry<String, Object> entry : context.entrySet()) {
            String key = entry.getKey();
            Object value = entry.getValue();

            if ("wf".equals(key) && value instanceof Map<?, ?> wfMapRaw) {
                mergeWf(wf, wfMapRaw);
                continue;
            }

            if ("variables".equals(key) && value instanceof Map<?, ?> variablesRaw) {
                mergeMapIntoTable(initVariables, variablesRaw);
                continue;
            }

            if ("initVariables".equals(key) && value instanceof Map<?, ?> initRaw) {
                mergeMapIntoTable(initVariables, initRaw);
                continue;
            }

            globals.set(key, converter.javaToLua(value));
        }

        wf.set("vars", vars);
        wf.set("initVariables", initVariables);
        globals.set("wf", wf);
    }

    private void mergeWf(LuaTable wf, Map<?, ?> wfMapRaw) {
        LuaTable vars = ensureTableField(wf, "vars");
        LuaTable initVariables = ensureTableField(wf, "initVariables");

        for (Map.Entry<?, ?> e : wfMapRaw.entrySet()) {
            if (!(e.getKey() instanceof String key)) {
                continue;
            }
            Object value = e.getValue();

            if ("vars".equals(key) && value instanceof Map<?, ?> varsRaw) {
                mergeMapIntoTable(vars, varsRaw);
            } else if ("initVariables".equals(key) && value instanceof Map<?, ?> initRaw) {
                mergeMapIntoTable(initVariables, initRaw);
            } else {
                wf.set(key, converter.javaToLua(value));
            }
        }
    }

    private void mergeMapIntoTable(LuaTable table, Map<?, ?> source) {
        for (Map.Entry<?, ?> e : source.entrySet()) {
            if (e.getKey() == null) {
                continue;
            }
            table.set(converter.javaToLua(e.getKey()), converter.javaToLua(e.getValue()));
        }
    }

    private LuaTable ensureWfTable(Globals g) {
        LuaValue wfVal = g.get("wf");
        if (wfVal.istable()) {
            return wfVal.checktable();
        }
        LuaTable wf = new LuaTable();
        g.set("wf", wf);
        return wf;
    }

    private LuaTable ensureTableField(LuaTable root, String field) {
        LuaValue value = root.get(field);
        if (value.istable()) {
            return value.checktable();
        }
        LuaTable table = new LuaTable();
        root.set(field, table);
        return table;
    }
}
