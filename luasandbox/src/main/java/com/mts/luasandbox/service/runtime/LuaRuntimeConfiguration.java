package com.mts.luasandbox.service.runtime;

import com.mts.luasandbox.service.policy.LuaPolicyValidator;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;

@Configuration
public class LuaRuntimeConfiguration {

    @Bean
    public LuaRuntimeEngine luaRuntimeEngine(
            LuaPolicyValidator policyValidator,
            WhitelistGlobalsBuilder globalsBuilder,
            LuaContextInjector contextInjector,
            LuaValueConverter valueConverter,
            LuaErrorMapper errorMapper,
            @Value("${sandbox.runtime.engine:luaj}") String runtimeEngine
    ) {
        if (!"luaj".equalsIgnoreCase(runtimeEngine)) {
            throw new IllegalStateException("Unsupported runtime engine: " + runtimeEngine);
        }

        LuaRuntimeEngine engine = new LuaJRuntimeEngine(
                policyValidator,
                globalsBuilder,
                contextInjector,
                valueConverter,
                errorMapper
        );

        return engine;
    }
}
