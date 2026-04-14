package com.mts.luasandbox.service.policy;

import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

class LuaPolicyValidatorTest {

    private final LuaPolicyValidator validator = new LuaPolicyValidator();

    @Test
    void rejectsForbiddenIdentifier() {
        var result = validator.validate("return os.execute('ls')");
        assertFalse(result.allowed());
    }

    @Test
    void rejectsJsonPathAccess() {
        var result = validator.validate("return $.items[1]");
        assertFalse(result.allowed());
    }

    @Test
    void allowsWfDirectAccess() {
        var result = validator.validate("return wf.vars.counter + 1");
        assertTrue(result.allowed());
    }
}
