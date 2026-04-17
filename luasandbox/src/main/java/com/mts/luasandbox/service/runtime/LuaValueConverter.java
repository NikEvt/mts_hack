package com.mts.luasandbox.service.runtime;

import org.luaj.vm2.LuaTable;
import org.luaj.vm2.LuaValue;
import org.luaj.vm2.Varargs;
import org.springframework.stereotype.Component;

import java.util.List;
import java.util.Map;

@Component
public class LuaValueConverter {

    public LuaValue javaToLua(Object v) {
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
            case List<?> list -> {
                LuaTable t = new LuaTable();
                for (int i = 0; i < list.size(); i++) {
                    t.set(i + 1, javaToLua(list.get(i)));
                }
                return t;
            }
            case Map<?, ?> map -> {
                LuaTable t = new LuaTable();
                for (Map.Entry<?, ?> entry : map.entrySet()) {
                    t.set(javaToLua(entry.getKey()), javaToLua(entry.getValue()));
                }
                return t;
            }
            default -> {
                return LuaValue.valueOf(v.toString());
            }
        }
    }

    public String varargsToString(Varargs va) {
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
        int len = t.length();
        boolean isArray = len > 0;
        if (!isArray) {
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
}
