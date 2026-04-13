"""
Fast in-process Lua syntax check using tree-sitter.

Used as a pre-filter before the HTTP round-trip to the luasandbox /validate
endpoint. Eliminates the HTTP cost for the ~30-40% of first LLM attempts that
contain a syntax error.

Returns TsSyntaxResult with the same fields as SandboxValidationResult so the
AgentLoop retry logic needs no changes.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

logger = logging.getLogger(__name__)

_parser = None  # lazy-initialised
_AVAILABLE = False


def _get_parser():
    global _parser, _AVAILABLE
    if _parser is not None:
        return _parser
    try:
        import tree_sitter_lua  # type: ignore
        from tree_sitter import Language, Parser  # type: ignore

        LUA_LANGUAGE = Language(tree_sitter_lua.language())
        _parser = Parser(LUA_LANGUAGE)
        _AVAILABLE = True
        logger.info("tree-sitter-lua parser initialised.")
    except Exception as exc:
        logger.warning("tree-sitter-lua unavailable (%s). ts_check_syntax will be a no-op.", exc)
        _parser = False  # sentinel: tried and failed
    return _parser


@dataclass
class TsSyntaxResult:
    is_valid: bool
    error_message: str = ""
    error_line: int | None = None


def ts_check_syntax(code: str) -> TsSyntaxResult:
    """Parse `code` with tree-sitter-lua and report the first syntax error.

    Returns is_valid=True when tree-sitter is unavailable (graceful degradation).
    """
    parser = _get_parser()
    if not parser:
        return TsSyntaxResult(is_valid=True)

    tree = parser.parse(bytes(code, "utf-8"))
    root = tree.root_node

    if not root.has_error:
        return TsSyntaxResult(is_valid=True)

    # Walk the CST for the first ERROR or MISSING node
    error_node = _find_error_node(root)
    if error_node is None:
        return TsSyntaxResult(is_valid=False, error_message="syntax error (unknown location)")

    line = error_node.start_point[0] + 1  # 0-indexed → 1-indexed
    col = error_node.start_point[1] + 1
    kind = "unexpected token" if error_node.type == "ERROR" else f"missing {error_node.type!r}"
    msg = f"{kind} at column {col}"

    return TsSyntaxResult(is_valid=False, error_message=msg, error_line=line)


def _find_error_node(node):
    """DFS to find the first ERROR or MISSING node."""
    if node.type in ("ERROR", "MISSING") or node.is_missing:
        return node
    for child in node.children:
        result = _find_error_node(child)
        if result is not None:
            return result
    return None
