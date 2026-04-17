package com.mts.luasandbox.controller;

import com.mts.luasandbox.dto.ExecuteRequest;
import com.mts.luasandbox.dto.ExecuteResponse;
import com.mts.luasandbox.dto.ValidateRequest;
import com.mts.luasandbox.dto.ValidateResponse;
import com.mts.luasandbox.service.LuaExecutorService;
import lombok.RequiredArgsConstructor;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RestController;

import java.util.Map;

@RestController
@RequiredArgsConstructor
public class LuaSandboxController {

    private final LuaExecutorService luaExecutorService;

    @GetMapping("/health")
    public ResponseEntity<Map<String, String>> health() {
        return ResponseEntity.ok(Map.of("status", "ok"));
    }

    @PostMapping("/execute")
    public ResponseEntity<ExecuteResponse> execute(@RequestBody ExecuteRequest request) {
        return ResponseEntity.ok(luaExecutorService.execute(request));
    }

    @PostMapping("/validate")
    public ResponseEntity<ValidateResponse> validate(@RequestBody ValidateRequest request) {
        return ResponseEntity.ok(luaExecutorService.validate(request));
    }
}
