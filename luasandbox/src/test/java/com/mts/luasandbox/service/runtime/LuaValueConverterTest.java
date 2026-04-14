package com.mts.luasandbox.service.runtime;

import org.junit.jupiter.api.Test;

import java.util.Map;

import static org.junit.jupiter.api.Assertions.assertEquals;

class LuaValueConverterTest {

    private final LuaValueConverter converter = new LuaValueConverter();

    @Test
    void convertsMapUsingEntryKeysAndValues() {
        var lua = converter.javaToLua(Map.of("a", 1, "b", 2));
        assertEquals(1, lua.get("a").toint());
        assertEquals(2, lua.get("b").toint());
    }
}
