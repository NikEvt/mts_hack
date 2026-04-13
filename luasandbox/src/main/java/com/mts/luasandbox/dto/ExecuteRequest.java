package com.mts.luasandbox.dto;

import com.fasterxml.jackson.annotation.JsonProperty;
import lombok.Data;

import java.util.Map;

@Data
public class ExecuteRequest {
    private String code;
    private Map<String, Object> context;
    @JsonProperty("timeout_ms")
    private Long timeoutMs;
}
