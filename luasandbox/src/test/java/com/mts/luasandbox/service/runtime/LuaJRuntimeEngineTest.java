package com.mts.luasandbox.service.runtime;

import com.mts.luasandbox.dto.ExecuteRequest;
import com.mts.luasandbox.dto.ValidateRequest;
import com.mts.luasandbox.service.policy.LuaPolicyValidator;
import org.junit.jupiter.api.Test;

import java.util.Map;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

class LuaJRuntimeEngineTest {

    private final LuaJRuntimeEngine runtime = new LuaJRuntimeEngine(
            new LuaPolicyValidator(),
            new WhitelistGlobalsBuilder(),
            new LuaContextInjector(new LuaValueConverter()),
            new LuaValueConverter(),
            new LuaErrorMapper()
    );

    @Test
    void validatesPolicyViolationAsInvalid() {
        ValidateRequest request = new ValidateRequest();
        request.setCode("return os.execute('ls')");
        var response = runtime.validate(request);
        assertFalse(response.isValid());
        assertEquals("sandbox_violation", response.getError().getType());
    }

    @Test
    void executesUsingWfInitVariablesAsDataPath() {
        ExecuteRequest request = new ExecuteRequest();
        request.setCode("return wf.initVariables.seed + wf.vars.counter");
        request.setContext(Map.of(
                "wf", Map.of(
                        "vars", Map.of("counter", 2),
                        "initVariables", Map.of("seed", 10)
                )
        ));
        var response = runtime.execute(request);

        assertTrue(response.isSuccess());
        assertEquals("12", response.getStdout());
    }

    @Test
    void timesOutInfiniteLoop() {
        ExecuteRequest request = new ExecuteRequest();
        request.setCode("while true do end");
        request.setTimeoutMs(50L);

        var response = runtime.execute(request);
        assertFalse(response.isSuccess());
        assertEquals("timeout", response.getError().getType());
    }
}
