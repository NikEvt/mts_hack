package com.mts.luasandbox.service.policy;

import org.springframework.stereotype.Component;

import java.util.LinkedHashSet;
import java.util.Set;
import java.util.regex.Pattern;

@Component
public class LuaPolicyValidator {

    private static final Set<String> FORBIDDEN_IDENTIFIERS = Set.of(
            "os", "io", "package", "dofile", "loadfile", "require", "debug"
    );

    private static final Pattern JSON_PATH_PATTERN = Pattern.compile("\\$\\s*\\.");

    public PolicyValidationResult validate(String code) {
        if (code == null || code.isBlank()) {
            return PolicyValidationResult.denied("Code is empty");
        }

        if (JSON_PATH_PATTERN.matcher(code).find()) {
            return PolicyValidationResult.denied(
                    "JsonPath is forbidden; use direct Lua field access via wf.vars or wf.initVariables"
            );
        }

        Set<String> violations = new LinkedHashSet<>();
        for (String identifier : FORBIDDEN_IDENTIFIERS) {
            Pattern forbiddenPattern = Pattern.compile("(?<![\\w])" + identifier + "(?![\\w])");
            if (forbiddenPattern.matcher(code).find()) {
                violations.add(identifier);
            }
        }

        if (!violations.isEmpty()) {
            return PolicyValidationResult.denied(
                    "Forbidden identifiers used: " + String.join(", ", violations)
            );
        }

        return PolicyValidationResult.ok();
    }
}
