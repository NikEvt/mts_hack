package com.mts.luasandbox.service.runtime;

import com.mts.luasandbox.dto.ErrorDetail;
import org.springframework.stereotype.Component;

import java.util.concurrent.atomic.AtomicBoolean;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

@Component
public class LuaErrorMapper {

    private static final Pattern LINE_PATTERN = Pattern.compile(":(\\d+):");

    public ErrorDetail toSyntaxError(String rawMessage) {
        return ErrorDetail.builder()
                .type("syntax")
                .message(extractMessage(rawMessage))
                .line(extractLine(rawMessage))
                .build();
    }

    public ErrorDetail toRuntimeError(String rawMessage, AtomicBoolean timedOut) {
        return ErrorDetail.builder()
                .type(classifyRuntimeError(rawMessage, timedOut))
                .message(extractMessage(rawMessage))
                .line(extractLine(rawMessage))
                .build();
    }

    public ErrorDetail sandboxViolation(String message) {
        return ErrorDetail.builder()
                .type("sandbox_violation")
                .message(message)
                .build();
    }

    private String classifyRuntimeError(String msg, AtomicBoolean timedOut) {
        if (timedOut.get()) return "timeout";
        if (msg != null && msg.contains("timeout")) return "timeout";
        if (msg != null && msg.contains("sandbox_violation")) return "sandbox_violation";
        return "runtime";
    }

    private String extractMessage(String raw) {
        if (raw == null) return "unknown error";
        String stripped = raw.replaceFirst("^\\[.*?]:\\d+:\\s*", "");
        return stripped.isEmpty() ? raw : stripped;
    }

    private Integer extractLine(String raw) {
        if (raw == null) return null;
        Matcher m = LINE_PATTERN.matcher(raw);
        if (m.find()) {
            try {
                return Integer.parseInt(m.group(1));
            } catch (NumberFormatException ignored) {
                return null;
            }
        }
        return null;
    }
}
