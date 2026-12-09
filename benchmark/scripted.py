"""A scripted model for benchmark scenarios that need a trajectory the rule-based model
would never produce (for example, reading a path that does not exist)."""

from __future__ import annotations

from typing import Any

from agentledger.models import final, tool_calls, with_usage


class ScriptedModel:
    def __init__(self, script: tuple[dict[str, Any], ...]) -> None:
        self._script = list(script)

    def complete(self, request: dict[str, Any]) -> dict[str, Any]:
        step = int(request["step"])
        if step >= len(self._script):
            return with_usage(request, final("No further action planned."))
        return with_usage(request, self._script[step])


def call(name: str, **args: Any) -> dict[str, Any]:
    return tool_calls({"name": name, "args": args})


def answer(text: str) -> dict[str, Any]:
    return final(text)
