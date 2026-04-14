package ru.komandaa;

class MockCodeGenerator implements CodeGenerator {
    @Override
    public String generate(String prompt) {
        String safePrompt = prompt.replace("\\", "\\\\").replace("\"", "\\\"");
        return String.format("""
                --[[
                    Mock generated Lua code
                    User prompt: %s
                ]]
                
                local function process()
                    print("Processing request: %s")
                    -- TODO: implement actual logic based on the prompt
                    return { status = "ok", message = "Mock execution" }
                end
                
                local result = process()
                print("Result: " .. tostring(result))
                """, safePrompt, safePrompt);
    }

    @Override
    public String getDescription() {
        return "Local Mock (no network)";
    }
}