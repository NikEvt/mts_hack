"""
Query normalisation: extract structured intent from a raw user prompt.

Fully synchronous, no LLM call, sub-millisecond.
"""

import re
from dataclasses import dataclass, field


_RU_TO_EN: dict[str, str] = {
    "массив": "array",
    "массивы": "array",
    "переменная": "variable",
    "переменные": "variables",
    "фильтр": "filter",
    "фильтровать": "filter",
    "отфильтруй": "filter",
    "дата": "datetime",
    "время": "time",
    "таймстамп": "timestamp",
    "строка": "string",
    "число": "number",
    "таблица": "table",
    "список": "list",
    "последний": "last",
    "первый": "first",
    "получи": "get",
    "увеличь": "increment",
    "уменьши": "decrement",
    "верни": "return",
    "создай": "create",
    "удали": "remove",
    "проверь": "check",
    "сложи": "sum",
    "посчитай": "count",
}

_STOPWORDS: frozenset[str] = frozenset({
    "а", "и", "в", "с", "на", "для", "из", "по", "до", "от",
    "то", "так", "как", "что", "это", "все", "или", "не", "же",
    "the", "a", "an", "of", "in", "to", "for", "is", "are", "be",
    "that", "this", "with", "from", "by", "at", "on",
})

_CONTEXT_SUFFIX_RE = re.compile(r"\n\nКонтекст:\s*\{.*", re.DOTALL)
_LUA_VERSION_RE = re.compile(r"[Ll]ua\s*([\d.]+)")

# Task type patterns: granular operation type for few-shot selection.
# First match wins. Order matters: more specific first.
_TASK_TYPE_PATTERNS: list[tuple[str, list[str]]] = [
    ("filter", [
        r"\bфильтр", r"\bfilter\b", r"\bexclude\b", r"\binclude only\b",
        r"\bоставь только", r"\bubrat", r"\bвключи только", r"\bисключи",
    ]),
    ("aggregate", [
        r"\bсумм", r"\bsum\b", r"\bсчитай", r"\bcount\b", r"\bколичество",
        r"\bсреднее", r"\baverage\b", r"\bavg\b", r"\bmax\b", r"\bmin\b",
        r"\bмаксим", r"\bминим", r"\breduc", r"\bредукц",
    ]),
    ("transform", [
        r"\bпреобразу", r"\bconvert\b", r"\bформат", r"\bformat\b",
        r"\bmap\b", r"\bмапп", r"\bпримени", r"\bapply\b", r"\bнормализ",
        r"\bnormaliz", r"\bзамен", r"\breplace\b",
    ]),
    ("date", [
        r"\bISO\s*8601\b", r"\bunix\s*timestamp\b", r"os\.time",
        r"\bдата\b", r"\bвремя\b", r"\btimestamp\b", r"\bdatetime\b",
        r"\bdate\b", r"\bразниц.*дат", r"\bdate.*diff", r"\bвозраст",
        r"\bage\b", r"\bдней", r"\bdays\b",
    ]),
    ("string", [
        r"string\.", r"\bconcat\b", r"\bsplit\b", r"\bстрок",
        r"\bsubstr", r"\bподстрок", r"\btrim\b", r"\bstrip\b",
        r"\bзаглавн", r"\bupper\b", r"\blower\b", r"\bшаблон",
    ]),
    ("lookup", [
        r"\bнайди\b", r"\bfind\b", r"\bпоиск\b", r"\bsearch\b",
        r"\bпоследний\b", r"\blast\b", r"\bпервый\b", r"\bfirst\b",
        r"\bget\b.*\bby\b", r"\bполучи\b", r"\bextract\b",
    ]),
    ("recursive", [
        r"\bрекурс", r"\brecursi", r"\bфибоначч", r"\bfibonacci",
        r"\bфакториал", r"\bfactorial", r"\bобход дерева", r"\btree.*traversal",
        r"\bmemoiz", r"\bмемоиз",
    ]),
    ("validate", [
        r"\bвалид", r"\bvalid", r"\bпроверь\b", r"\bcheck\b",
        r"\bis\s+valid", r"\bявляется ли", r"\bсоответству",
    ]),
]

# Framework hint patterns: (hint_name, list_of_patterns)
_FRAMEWORK_PATTERNS: list[tuple[str, list[str]]] = [
    ("wf_vars", [
        r"wf\.vars", r"wf\.initVariables", r"workflow\s+variable",
        r"переменн", r"wf\.vars",
    ]),
    ("utils_array", [
        r"_utils\.array", r"\barray\b", r"\bмассив", r"\bфильтр",
        r"\bipairs\b", r"table\.insert",
    ]),
    ("datetime", [
        r"\bISO\s*8601\b", r"\bunix\s*timestamp\b", r"os\.time",
        r"\bдата\b", r"\bвремя\b", r"\btimestamp\b", r"\bdatetime\b",
        r"\bdate\b", r"\btime\b",
    ]),
    ("string_ops", [
        r"string\.", r"\bconcat\b", r"\bformat\b", r"\bsplit\b",
        r"\bстрок", r"string\.format",
    ]),
    ("algorithms", [
        r"\bрекурс", r"\brecursi", r"\bфибоначч", r"\bfibonacci",
        r"\bфакториал", r"\bfactorial", r"\bсортировк", r"\bsort",
        r"\bбинарн", r"\bbinary\s+search", r"\bобход", r"\btraversal",
        r"\bглубин", r"\bdepth", r"\bалгоритм", r"\balgorithm",
        r"\bмемоиз", r"\bmemoi", r"\binsert.*sort", r"\bquicksort",
    ]),
]


@dataclass
class NormalisedQuery:
    task_description: str
    framework_hint: str  # "wf_vars" | "utils_array" | "datetime" | "string_ops" | "algorithms" | ""
    task_type: str       # "filter" | "aggregate" | "transform" | "date" | "string" | "lookup" | "recursive" | "validate" | ""
    lua_version: str     # "5.2" | ""
    keywords: list[str] = field(default_factory=list)


class QueryNormaliser:
    """Extracts a NormalisedQuery from a raw user prompt."""

    FRAMEWORK_PATTERNS = _FRAMEWORK_PATTERNS

    def normalise(self, raw_prompt: str) -> NormalisedQuery:
        # 1. Strip context JSON suffix
        task = _CONTEXT_SUFFIX_RE.sub("", raw_prompt).strip()

        # 2. Detect Lua version
        lua_version = ""
        m = _LUA_VERSION_RE.search(task)
        if m:
            lua_version = m.group(1)

        # 3. Framework hint (first match wins)
        framework_hint = ""
        for hint, patterns in _FRAMEWORK_PATTERNS:
            for pat in patterns:
                if re.search(pat, task, re.IGNORECASE):
                    framework_hint = hint
                    break
            if framework_hint:
                break

        # 3b. Task type: granular operation type for few-shot selection (first match wins)
        task_type = ""
        for ttype, patterns in _TASK_TYPE_PATTERNS:
            for pat in patterns:
                if re.search(pat, task, re.IGNORECASE):
                    task_type = ttype
                    break
            if task_type:
                break

        # 4. Russian→English keyword substitution for BM25
        translated = self._translate(task)

        # 5. Tokenise → keyword list
        tokens = re.split(r"[\s\W]+", translated.lower())
        keywords = [
            t for t in tokens
            if t and len(t) > 1 and t not in _STOPWORDS
        ]
        # deduplicate while preserving order
        seen: set[str] = set()
        deduped: list[str] = []
        for kw in keywords:
            if kw not in seen:
                seen.add(kw)
                deduped.append(kw)

        return NormalisedQuery(
            task_description=task,
            framework_hint=framework_hint,
            task_type=task_type,
            lua_version=lua_version,
            keywords=deduped,
        )

    def _translate(self, text: str) -> str:
        result = text
        for ru, en in _RU_TO_EN.items():
            result = re.sub(r"\b" + re.escape(ru) + r"\b", en, result, flags=re.IGNORECASE)
        return result
