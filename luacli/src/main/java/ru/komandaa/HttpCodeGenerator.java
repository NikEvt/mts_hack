package ru.komandaa;

import java.net.URI;

import java.net.URL;
import java.net.HttpURLConnection;
import java.io.OutputStream;
import java.nio.charset.StandardCharsets;
import java.util.Scanner;

class HttpCodeGenerator implements CodeGenerator {
    final String endpoint;

    HttpCodeGenerator(String endpoint) {
        this.endpoint = endpoint;
    }

    @Override
    public String generate(String prompt) {
        try {
            URL url = URI.create(endpoint).toURL();   // вместо new URL(endpoint)
            HttpURLConnection conn = (HttpURLConnection) url.openConnection();
            conn.setRequestMethod("POST");
            conn.setRequestProperty("Content-Type", "application/json; utf-8");
            conn.setRequestProperty("Accept", "application/json");
            conn.setDoOutput(true);

            String jsonInput = String.format("{\"prompt\":\"%s\"}", escapeJson(prompt));

            try (OutputStream os = conn.getOutputStream()) {
                byte[] input = jsonInput.getBytes(StandardCharsets.UTF_8);
                os.write(input, 0, input.length);
            }

            int code = conn.getResponseCode();
            if (code == HttpURLConnection.HTTP_OK) {
                try (Scanner sc = new Scanner(conn.getInputStream(), StandardCharsets.UTF_8)) {
                    String responseBody = sc.useDelimiter("\\A").next();
                    return extractCodeFromJson(responseBody);
                }
            } else {
                return "-- HTTP error: " + code + " (" + conn.getResponseMessage() + ")";
            }
        } catch (Exception e) {
            return "-- Exception: " + e.getClass().getSimpleName() + ": " + e.getMessage();
        }
    }

    @Override
    public String getDescription() {
        return "HTTP Agent at " + endpoint;
    }

    boolean checkAvailability() {
        try {
            URL url = URI.create(endpoint.replace("/generate", "/health")).toURL();   // аналогично
            HttpURLConnection conn = (HttpURLConnection) url.openConnection();
            conn.setRequestMethod("GET");
            conn.setConnectTimeout(2000);
            conn.setReadTimeout(2000);
            return conn.getResponseCode() == 200;
        } catch (Exception e) {
            return false;
        }
    }

    private String escapeJson(String s) {
        return s.replace("\\", "\\\\").replace("\"", "\\\"").replace("\n", "\\n");
    }

    private String extractCodeFromJson(String json) {
        int idx = json.indexOf("\"code\"");
        if (idx == -1) return "-- No 'code' field in response\n" + json;
        int start = json.indexOf("\"", idx + 6) + 1;
        int end = json.indexOf("\"", start);
        if (start == 0 || end == -1) return "-- Malformed JSON";
        String code = json.substring(start, end);
        return code.replace("\\n", "\n").replace("\\\"", "\"");
    }
}