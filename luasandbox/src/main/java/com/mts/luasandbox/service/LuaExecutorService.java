package com.mts.luasandbox.service;

import com.mts.luasandbox.dto.ExecuteRequest;
import com.mts.luasandbox.dto.ExecuteResponse;
import com.mts.luasandbox.dto.ValidateRequest;
import com.mts.luasandbox.dto.ValidateResponse;
import com.mts.luasandbox.service.runtime.LuaRuntimeEngine;
import lombok.extern.slf4j.Slf4j;
import org.springframework.stereotype.Service;

@Slf4j
@Service
public class LuaExecutorService {

    private final LuaRuntimeEngine runtimeEngine;

    public LuaExecutorService(LuaRuntimeEngine runtimeEngine) {
        this.runtimeEngine = runtimeEngine;
        log.info(
                "Lua sandbox runtime initialized: engine={} dialect={}",
                runtimeEngine.engineName(),
                runtimeEngine.dialectDescriptor()
        );
    }

    public ExecuteResponse execute(ExecuteRequest request) {
        return runtimeEngine.execute(request);
    }

    public ValidateResponse validate(ValidateRequest request) {
        return runtimeEngine.validate(request);
    }
}
