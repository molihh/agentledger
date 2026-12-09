"""Tool protocol, registry and the built-in workspace tools."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Protocol

from .errors import TOOL_DUPLICATE, TOOL_PATH_ESCAPE, TOOL_UNKNOWN, LedgerError

_WORD = re.compile(r"\w+", re.UNICODE)


class Tool(Protocol):
    name: str

    def schema(self) -> dict[str, Any]: ...

    def call(self, args: dict[str, Any]) -> dict[str, Any]: ...


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, Tool] = {}

    def register(self, tool: Tool) -> None:
        if tool.name in self._tools:
            raise LedgerError(TOOL_DUPLICATE, tool.name)
        self._tools[tool.name] = tool

    def get(self, name: str) -> Tool:
        try:
            return self._tools[name]
        except KeyError:
            raise LedgerError(TOOL_UNKNOWN, name) from None

    def specs(self, names: tuple[str, ...] | list[str]) -> list[dict[str, Any]]:
        """Specs in the caller's order; the order is part of the frozen model request."""
        return [self.get(name).schema() for name in names]


class SearchTool:
    name = "search"

    def __init__(self, workspace: Path) -> None:
        self.workspace = Path(workspace)

    def schema(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "description": "Keyword search over the workspace documents.",
            "args": {"query": "string"},
        }

    def call(self, args: dict[str, Any]) -> dict[str, Any]:
        terms = _WORD.findall(str(args.get("query", "")).lower())
        hits: list[dict[str, Any]] = []
        for path in sorted(self.workspace.rglob("*.md")):
            if not path.is_file():
                continue
            text = path.read_text(encoding="utf-8")
            lowered = text.lower()
            score = sum(lowered.count(term) for term in terms)
            if score:
                hits.append({"path": path.relative_to(self.workspace).as_posix(), "score": score})
        hits.sort(key=lambda hit: (-hit["score"], hit["path"]))
        return {"hits": hits[:5]}


class ReadTool:
    name = "read"

    def __init__(self, workspace: Path) -> None:
        self.workspace = Path(workspace).resolve()

    def schema(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "description": "Read one document from the workspace.",
            "args": {"path": "string"},
        }

    def call(self, args: dict[str, Any]) -> dict[str, Any]:
        relative = str(args.get("path", ""))
        target = (self.workspace / relative).resolve()
        if not target.is_relative_to(self.workspace):
            raise LedgerError(TOOL_PATH_ESCAPE, relative)
        if not target.is_file():
            return {"error": "NOT_FOUND", "path": relative}
        return {"path": relative, "text": target.read_text(encoding="utf-8")}


def build_registry(workspace: Path) -> ToolRegistry:
    registry = ToolRegistry()
    registry.register(SearchTool(workspace))
    registry.register(ReadTool(workspace))
    return registry
