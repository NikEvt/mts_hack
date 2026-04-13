"""
Lua source chunker using tree-sitter-lua.

Splits .lua files into semantically coherent chunks (one per function /
table constructor / module-return / method). Also extracts fenced ```lua
blocks from Markdown files.

Priority order (first matching rule wins per node):
  1. function_declaration / local_function  → kind="function"
  2. Method (function name contains ':')    → kind="function"
  3. Table constructor with >2 fields       → kind="table"
  4. Top-level return_statement             → kind="module_return"
  5. Fenced ```lua block in .md files       → kind="fenced_code"

Chunks shorter than MIN_CHARS are dropped.
Chunks longer than MAX_CHARS are hard-truncated at the nearest line boundary.
If tree-sitter produces 0 chunks, the whole file is returned as one chunk
(graceful fallback so the corpus is never empty after indexing).
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from pathlib import Path

logger = logging.getLogger(__name__)

MIN_CHARS = 20
MAX_CHARS = 1500

# tree-sitter-lua node types (tree-sitter-grammars/tree-sitter-lua grammar)
_FUNC_TYPES = ("function_declaration", "local_function")
_ASSIGN_TYPES = ("assignment_statement", "local_variable_declaration")

_lua_parser = None
_AVAILABLE = False


def _get_lua_parser():
    global _lua_parser, _AVAILABLE
    if _lua_parser is not None:
        return _lua_parser
    try:
        import tree_sitter_lua  # type: ignore
        from tree_sitter import Language, Parser  # type: ignore

        LUA_LANGUAGE = Language(tree_sitter_lua.language())
        _lua_parser = Parser(LUA_LANGUAGE)
        _AVAILABLE = True
        logger.info("tree-sitter-lua parser initialised successfully.")
    except Exception as exc:
        logger.info("tree-sitter-lua unavailable (%s). Will use whole-file fallback.", exc)
        _lua_parser = False
    return _lua_parser


@dataclass
class Chunk:
    text: str
    symbol: str        # e.g. "_utils.array.new", "ensureArray"
    kind: str          # "function"|"table"|"module_return"|"fenced_code"|"doc_section"
    source_path: str
    start_line: int    # 1-indexed
    end_line: int      # 1-indexed


class LuaChunker:
    """Parses Lua and Markdown files into Chunk objects."""

    def __init__(self) -> None:
        _get_lua_parser()  # warm up

    def chunk_file(self, path: str) -> list[Chunk]:
        p = Path(path)
        text = p.read_text(encoding="utf-8", errors="replace")
        if p.suffix == ".md":
            return self._chunk_markdown(text, path)
        return self.chunk_string(text, source_label=path)

    def chunk_string(self, code: str, source_label: str = "<inline>") -> list[Chunk]:
        """Chunk a Lua code string.

        Falls back to whole-file chunk if tree-sitter is unavailable or
        produces no results.
        """
        parser = _get_lua_parser()
        if not parser:
            return _fallback_chunk(code, source_label)

        tree = parser.parse(bytes(code, "utf-8"))
        lines = code.splitlines()
        chunks: list[Chunk] = []

        for node in tree.root_node.children:
            found = self._extract_node(node, lines, source_label)
            chunks.extend(found)

        result = [c for c in chunks if len(c.text) >= MIN_CHARS]

        # If tree-sitter parsed OK but matched nothing, fall back to whole-file chunk
        if not result:
            logger.info(
                "tree-sitter matched 0 nodes in %s (root children types: %s) — whole-file fallback.",
                source_label,
                [n.type for n in tree.root_node.children[:8]],
            )
            return _fallback_chunk(code, source_label)

        return result

    # ── Private ────────────────────────────────────────────────────────────────

    def _extract_node(self, node, lines: list[str], source_label: str) -> list[Chunk]:
        """Try to extract a chunk from a top-level CST node."""
        ntype = node.type

        # Named function: function foo() end
        # Local function:  local function foo() end
        if ntype in _FUNC_TYPES:
            symbol = self._function_name(node, ntype)
            return [self._make_chunk(node, lines, symbol, "function", source_label)]

        # Assignment where RHS is a table constructor with >2 fields
        if ntype in _ASSIGN_TYPES:
            table_chunk = self._try_table_chunk(node, lines, source_label)
            if table_chunk:
                return [table_chunk]

        # Top-level return
        if ntype == "return_statement":
            return [self._make_chunk(node, lines, "<module_return>", "module_return", source_label)]

        # Recurse one level for do-blocks etc. (not deeper to avoid noise)
        result = []
        for child in node.children:
            if child.type in _FUNC_TYPES:
                symbol = self._function_name(child, child.type)
                result.append(self._make_chunk(child, lines, symbol, "function", source_label))
        return result

    def _function_name(self, node, ntype: str) -> str:
        """Extract function name from a function_declaration or local_function node."""
        for child in node.children:
            # function_declaration uses a 'function_name' composite node
            if child.type == "function_name":
                return child.text.decode("utf-8", errors="replace")
            # local_function uses a plain identifier
            if child.type == "identifier":
                return child.text.decode("utf-8", errors="replace")
            # dot or method index expressions
            if child.type in ("dot_index_expression", "method_index_expression"):
                return child.text.decode("utf-8", errors="replace")
        # Last resort: grab any named text child
        for child in node.children:
            if child.is_named and child.type not in ("parameters", "block", "function_body"):
                return child.text.decode("utf-8", errors="replace")
        return "<anonymous>"

    def _try_table_chunk(self, node, lines: list[str], source_label: str) -> Chunk | None:
        """Extract chunk if assignment RHS is a table constructor with >2 fields."""
        lhs = ""
        for child in node.children:
            if child.type in ("variable_list", "name_list", "attribute_list"):
                raw = child.text.decode("utf-8", errors="replace")
                lhs = raw.split(",")[0].strip()
                break
            if child.type == "identifier":
                lhs = child.text.decode("utf-8", errors="replace")
                break

        for child in node.children:
            if child.type == "table_constructor":
                fields = [c for c in child.children if c.type == "field"]
                if len(fields) > 2:
                    return self._make_chunk(node, lines, lhs or "<table>", "table", source_label)
        return None

    def _make_chunk(self, node, lines: list[str], symbol: str, kind: str, source_label: str) -> Chunk:
        start = node.start_point[0]   # 0-indexed row
        end = node.end_point[0]       # 0-indexed row
        text = "\n".join(lines[start:end + 1])
        text = _truncate(text, MAX_CHARS)
        return Chunk(
            text=text,
            symbol=symbol,
            kind=kind,
            source_path=source_label,
            start_line=start + 1,
            end_line=end + 1,
        )

    def _chunk_markdown(self, text: str, source_label: str) -> list[Chunk]:
        """Extract fenced ```lua blocks from Markdown."""
        chunks: list[Chunk] = []
        lines = text.splitlines()
        i = 0
        current_heading = "<doc>"
        while i < len(lines):
            line = lines[i]
            if line.startswith("#"):
                current_heading = line.lstrip("#").strip()
            if re.match(r"^```lua\s*$", line.strip()):
                start_i = i + 1
                end_i = start_i
                while end_i < len(lines) and not lines[end_i].strip().startswith("```"):
                    end_i += 1
                block = "\n".join(lines[start_i:end_i])
                if len(block) >= MIN_CHARS:
                    chunks.append(Chunk(
                        text=_truncate(block, MAX_CHARS),
                        symbol=current_heading,
                        kind="fenced_code",
                        source_path=source_label,
                        start_line=start_i + 1,
                        end_line=end_i + 1,
                    ))
                i = end_i + 1
            else:
                i += 1
        return chunks


def _fallback_chunk(code: str, source_label: str) -> list[Chunk]:
    """Return the whole file as one chunk (tree-sitter unavailable or found nothing)."""
    text = _truncate(code.strip(), MAX_CHARS)
    if len(text) < MIN_CHARS:
        return []
    lines = code.splitlines()
    return [Chunk(
        text=text,
        symbol="<file>",
        kind="function",
        source_path=source_label,
        start_line=1,
        end_line=len(lines),
    )]


def _truncate(text: str, max_chars: int) -> str:
    if len(text) <= max_chars:
        return text
    truncated = text[:max_chars]
    last_nl = truncated.rfind("\n")
    if last_nl > 0:
        truncated = truncated[:last_nl]
    return truncated
