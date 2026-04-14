package com.mts.luasandbox.service.runtime;

import com.mts.luasandbox.dto.ExecuteRequest;
import com.mts.luasandbox.dto.ExecuteResponse;
import com.mts.luasandbox.dto.ValidateRequest;
import com.mts.luasandbox.dto.ValidateResponse;

public interface LuaRuntimeEngine {

    String engineName();

    String dialectDescriptor();

    boolean nativeLua55();

    ExecuteResponse execute(ExecuteRequest request);

    ValidateResponse validate(ValidateRequest request);
}
