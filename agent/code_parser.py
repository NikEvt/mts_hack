"""
Извлечение Lua-кода из сырого ответа языковой модели.

Модель может обернуть код в markdown-блоки, в тег lua{...}lua,
или вовсе ответить "голым" кодом с предисловием на естественном языке.
Модуль пробует каждый вариант по убыванию надёжности.
"""


# Строки, с которых начинаются фразы-предисловия, а не код.
# Фильтруем их при fallback-парсинге "голого" ответа.
_PREAMBLE_PREFIXES = (
    "here ",
    "this ",
    "the ",
    "sure",
    "of course",
    "i'll",
    "i will",
    "below",
    "certainly",
    "вот ",
    "конечно",
)


def extract_lua_code(raw_response: str) -> str:
    """Возвращает Lua-код, извлечённый из сырого ответа LLM.

    Перебирает стратегии в порядке убывания надёжности:
      1. Блок ```lua ... ```
      2. Блок ``` ... ```
      3. Тег lua{ ... }lua
      4. Весь ответ, за исключением строк-предисловий

    Всегда возвращает непустую строку — в худшем случае исходный ответ.
    """
    stripped = raw_response.strip()

    code = (
        _extract_fenced_lua(stripped)
        or _extract_fenced_generic(stripped)
        or _extract_lua_tag(stripped)
        or _extract_raw(stripped)
    )

    return code.strip()


# ── Вспомогательные функции ───────────────────────────────────────────────────


def _extract_fenced_lua(text: str) -> str:
    """Парсит блок ```lua ... ```."""
    marker = "```lua"
    if marker not in text:
        return ""

    start = text.index(marker) + len(marker)
    try:
        end = text.index("```", start)
    except ValueError:
        return ""

    return text[start:end]


def _extract_fenced_generic(text: str) -> str:
    """Парсит блок ``` ... ``` (без указания языка)."""
    if text.count("```") < 2:
        return ""

    start = text.index("```") + 3
    try:
        end = text.index("```", start)
    except ValueError:
        return ""

    return text[start:end]


def _extract_lua_tag(text: str) -> str:
    """Парсит формат lua{ ... }lua (нативный формат LowCode-платформы)."""
    open_tag = "lua{"
    close_tag = "}lua"

    if open_tag not in text or close_tag not in text:
        return ""

    start = text.index(open_tag) + len(open_tag)
    end = text.index(close_tag, start)
    return text[start:end]


def _extract_raw(text: str) -> str:
    """Fallback: возвращает ответ целиком, отфильтровав строки-предисловия."""
    lines = [
        line for line in text.splitlines()
        if not line.lower().strip().startswith(_PREAMBLE_PREFIXES)
    ]
    return "\n".join(lines)
