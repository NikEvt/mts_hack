import java.util.Scanner;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

public class LuaCLI {
    private static final String RESET = "\u001B[0m";
    private static final String KEYWORD = "\u001B[34m";   // синий
    private static final String COMMENT = "\u001B[32m";    // зелёный
    private static final String STRING = "\u001B[33m";     // жёлтый
    private static final String NUMBER = "\u001B[35m";     // фиолетовый
    private static final String OPERATOR = "\u001B[36m";   // циан

    public static void main(String[] args) {
        CodeGenerator generator = new MockCodeGenerator();
        //CodeGenerator generator = new HttpCodeGenerator("http://localhost:8080/generate");

        if (args.length > 0) {
            String prompt = String.join(" ", args);
            String code = generator.generate(prompt);
            System.out.println(syntaxHighlight(code));
        } else {
            System.out.println("Lua Code Generator CLI (Mock only)");
            System.out.println("Connected to: " + generator.getDescription());
            System.out.println("Enter your prompt (type 'exit' to quit):");
            try (Scanner scanner = new Scanner(System.in)) {
                while (true) {
                    System.out.print("> ");
                    String prompt = scanner.nextLine();
                    if (prompt.equalsIgnoreCase("exit")) break;
                    if (prompt.isBlank()) continue;

                    String code = generator.generate(prompt);
                    System.out.println(syntaxHighlight(code));
                    System.out.println();
                }
            }
        }
    }

    private static String syntaxHighlight(String luaCode) {
        StringBuilder result = new StringBuilder();
        String[] keywords = {
                "and", "break", "do", "else", "elseif", "end", "false", "for", "function",
                "goto", "if", "in", "local", "nil", "not", "or", "repeat", "return", "then",
                "true", "until", "while", "print"
        };
        java.util.Set<String> keywordSet = new java.util.HashSet<>(java.util.Arrays.asList(keywords));

        final int NORMAL = 0;
        final int SINGLE_QUOTE_STRING = 1;
        final int DOUBLE_QUOTE_STRING = 2;
        final int SINGLE_LINE_COMMENT = 3;
        final int MULTI_LINE_COMMENT = 4;

        int state = NORMAL;
        int i = 0;
        int length = luaCode.length();

        while (i < length) {
            char c = luaCode.charAt(i);

            if (state == NORMAL) {
                if (c == '-' && i + 1 < length && luaCode.charAt(i + 1) == '-') {
                    if (i + 2 < length && luaCode.charAt(i + 2) == '[' && i + 3 < length && luaCode.charAt(i + 3) == '[') {
                        state = MULTI_LINE_COMMENT;
                        result.append(COMMENT).append("--[[");
                        i += 4;
                        continue;
                    } else {
                        state = SINGLE_LINE_COMMENT;
                        result.append(COMMENT).append("--");
                        i += 2;
                        continue;
                    }
                }
                else if (c == '\'') {
                    state = SINGLE_QUOTE_STRING;
                    result.append(STRING).append(c);
                    i++;
                    continue;
                } else if (c == '"') {
                    state = DOUBLE_QUOTE_STRING;
                    result.append(STRING).append(c);
                    i++;
                    continue;
                }
                else if (Character.isDigit(c)) {
                    int start = i;
                    while (i < length && (Character.isDigit(luaCode.charAt(i)) || luaCode.charAt(i) == '.')) {
                        i++;
                    }
                    String number = luaCode.substring(start, i);
                    result.append(NUMBER).append(number).append(RESET);
                    continue;
                }
                else if (c == '=' || c == '~' || c == '<' || c == '>' || c == '+' || c == '-' || c == '*' || c == '/' || c == '%') {
                    String op = String.valueOf(c);
                    if (i + 1 < length) {
                        char next = luaCode.charAt(i + 1);
                        if ((c == '=' && next == '=') || (c == '~' && next == '=') ||
                                (c == '<' && next == '=') || (c == '>' && next == '=')) {
                            op = String.valueOf(c) + next;
                            i++;
                        }
                    }
                    result.append(OPERATOR).append(op).append(RESET);
                    i++;
                    continue;
                }
                else if (Character.isLetter(c)) {
                    int start = i;
                    while (i < length && (Character.isLetterOrDigit(luaCode.charAt(i)) || luaCode.charAt(i) == '_')) {
                        i++;
                    }
                    String word = luaCode.substring(start, i);
                    if (keywordSet.contains(word)) {
                        result.append(KEYWORD).append(word).append(RESET);
                    } else {
                        result.append(word);
                    }
                    continue;
                }
                else {
                    result.append(c);
                    i++;
                    continue;
                }
            }
            else if (state == SINGLE_QUOTE_STRING) {
                result.append(c);
                i++;
                if (c == '\'' && (i < 2 || luaCode.charAt(i - 2) != '\\')) {
                    result.append(RESET);
                    state = NORMAL;
                }
            }
            else if (state == DOUBLE_QUOTE_STRING) {
                result.append(c);
                i++;
                if (c == '"' && (i < 2 || luaCode.charAt(i - 2) != '\\')) {
                    result.append(RESET);
                    state = NORMAL;
                }
            }
            else if (state == SINGLE_LINE_COMMENT) {
                result.append(c);
                i++;
                if (c == '\n') {
                    result.append(RESET);
                    state = NORMAL;
                }
            }
            else if (state == MULTI_LINE_COMMENT) {
                result.append(c);
                i++;
                if (c == ']' && i + 1 < length && luaCode.charAt(i) == ']') {
                    result.append(']');
                    i++;
                    result.append(RESET);
                    state = NORMAL;
                }
            }
        }

        if (state != NORMAL) {
            result.append(RESET);
        }

        return result.toString();
    }
}