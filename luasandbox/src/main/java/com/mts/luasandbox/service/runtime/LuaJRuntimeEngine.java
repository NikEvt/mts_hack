package com.mts.luasandbox.service.runtime;

import com.mts.luasandbox.dto.ErrorDetail;
import com.mts.luasandbox.dto.ExecuteRequest;
import com.mts.luasandbox.dto.ExecuteResponse;
import com.mts.luasandbox.dto.ValidateRequest;
import com.mts.luasandbox.dto.ValidateResponse;
import com.mts.luasandbox.service.policy.PolicyValidationResult;
import com.mts.luasandbox.service.policy.LuaPolicyValidator;
import org.luaj.vm2.Globals;
import org.luaj.vm2.LuaError;
import org.luaj.vm2.LuaValue;
import org.luaj.vm2.Varargs;
import org.luaj.vm2.lib.jse.JsePlatform;

import java.io.StringReader;
import java.util.concurrent.ExecutionException;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.TimeoutException;
import java.util.concurrent.atomic.AtomicBoolean;

public class LuaJRuntimeEngine implements LuaRuntimeEngine {

    private static final long DEFAULT_TIMEOUT_MS = 5000L;
    private static final int EXECUTOR_THREADS = Math.max(2, Runtime.getRuntime().availableProcessors());

    private final ExecutorService threadPool = Executors.newFixedThreadPool(EXECUTOR_THREADS);
    private final LuaPolicyValidator policyValidator;
    private final WhitelistGlobalsBuilder globalsBuilder;
    private final LuaContextInjector contextInjector;
    private final LuaValueConverter valueConverter;
    private final LuaErrorMapper errorMapper;

    public LuaJRuntimeEngine(
            LuaPolicyValidator policyValidator,
            WhitelistGlobalsBuilder globalsBuilder,
            LuaContextInjector contextInjector,
            LuaValueConverter valueConverter,
            LuaErrorMapper errorMapper
    ) {
        this.policyValidator = policyValidator;
        this.globalsBuilder = globalsBuilder;
        this.contextInjector = contextInjector;
        this.valueConverter = valueConverter;
        this.errorMapper = errorMapper;
    }

    @Override
    public String engineName() {
        return "luaj";
    }

    @Override
    public String dialectDescriptor() {
        return "lua-5.5-compatible-subset";
    }

    @Override
    public boolean nativeLua55() {
        return false;
    }

    @Override
    public ExecuteResponse execute(ExecuteRequest request) {
        PolicyValidationResult policy = policyValidator.validate(request.getCode());
        if (!policy.allowed()) {
            return ExecuteResponse.builder()
                    .success(false)
                    .stdout("")
                    .error(errorMapper.sandboxViolation(policy.message()))
                    .build();
        }

        long timeoutMs = request.getTimeoutMs() != null ? request.getTimeoutMs() : DEFAULT_TIMEOUT_MS;
        AtomicBoolean timedOut = new AtomicBoolean(false);
        Future<ExecuteResponse> future = threadPool.submit(() -> runLua(request, timedOut));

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

    @Override
    public ValidateResponse validate(ValidateRequest request) {
        PolicyValidationResult policy = policyValidator.validate(request.getCode());
        if (!policy.allowed()) {
            return ValidateResponse.builder()
                    .valid(false)
                    .error(errorMapper.sandboxViolation(policy.message()))
                    .build();
        }

        Globals globals = JsePlatform.standardGlobals();
        try {
            globals.load(new StringReader(request.getCode()), "chunk");
            return ValidateResponse.builder().valid(true).build();
        } catch (LuaError e) {
            return ValidateResponse.builder()
                    .valid(false)
                    .error(errorMapper.toSyntaxError(e.getMessage()))
                    .build();
        }
    }

    private ExecuteResponse runLua(ExecuteRequest request, AtomicBoolean timedOut) {
        Globals globals = globalsBuilder.build(timedOut);
        contextInjector.inject(globals, request.getContext());

        LuaValue chunk;
        try {
            chunk = globals.load(new StringReader(request.getCode()), "chunk");
        } catch (LuaError e) {
            return ExecuteResponse.builder()
                    .success(false)
                    .stdout("")
                    .error(errorMapper.toSyntaxError(e.getMessage()))
                    .build();
        }

        try {
            Varargs result = chunk.invoke(LuaValue.NONE);
            return ExecuteResponse.builder()
                    .success(true)
                    .stdout(valueConverter.varargsToString(result))
                    .error(null)
                    .build();
        } catch (LuaError e) {
            return ExecuteResponse.builder()
                    .success(false)
                    .stdout("")
                    .error(errorMapper.toRuntimeError(e.getMessage(), timedOut))
                    .build();
        }
    }
}
