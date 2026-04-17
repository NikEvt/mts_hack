package com.mts.luasandbox.service.policy;

public final class PolicyValidationResult {

    private final boolean allowed;
    private final String message;

    private PolicyValidationResult(boolean allowed, String message) {
        this.allowed = allowed;
        this.message = message;
    }

    public static PolicyValidationResult ok() {
        return new PolicyValidationResult(true, null);
    }

    public static PolicyValidationResult denied(String message) {
        return new PolicyValidationResult(false, message);
    }

    public boolean allowed() {
        return allowed;
    }

    public String message() {
        return message;
    }
}
