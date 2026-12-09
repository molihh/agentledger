"""Model protocol and the offline deterministic model."""

from __future__ import annotations

from typing import Any, Protocol

from .canonical import canonical_json
from .errors import MODEL_UNKNOWN, LedgerError


class Model(Protocol):
    """A model turns a request into a response dict.

    ``request`` is ``{"system", "messages", "tools", "step"}``. A response is either
    ``{"type": "tool_calls", "calls": [{"name", "args"}]}`` or
    ``{"type": "final", "answer": str}``, optionally carrying ``usage``.
    """

    def complete(self, request: dict[str, Any]) -> dict[str, Any]: ...


def final(answer: str) -> dict[str, Any]:
    return {"type": "final", "answer": answer}


def tool_calls(*calls: dict[str, Any]) -> dict[str, Any]:
    return {"type": "tool_calls", "calls": list(calls)}


def approx_tokens(text: str) -> int:
    return max(1, len(text) // 4)


def with_usage(request: dict[str, Any], response: dict[str, Any]) -> dict[str, Any]:
    """Attach a deterministic token estimate so budget accounting works offline."""
    return {
        **response,
        "usage": {
            "input_tokens": approx_tokens(canonical_json(request)),
            "output_tokens": approx_tokens(canonical_json(response)),
        },
    }


def _first_content_line(text: str) -> str:
    for line in text.splitlines():
        stripped = line.strip()
        if stripped and not stripped.startswith("#"):
            return stripped
    return ""


class DeterministicModel:
    """Rule-based model with no network and no randomness.

    It exists so that runs, replays and regression suites are reproducible in CI without
    credentials, and so that divergence in a run can only come from the code under test.
    """

    def complete(self, request: dict[str, Any]) -> dict[str, Any]:
        available = {spec["name"] for spec in request["tools"]}
        results = [message for message in request["messages"] if message["role"] == "tool"]
        called = {message["name"] for message in results}
        question = request["messages"][0]["content"]

        if "search" in available and "search" not in called:
            return with_usage(request, tool_calls({"name": "search", "args": {"query": question}}))

        search: dict[str, Any] = next((m["result"] for m in results if m["name"] == "search"), {})
        hits = search.get("hits", [])
        if not hits:
            return with_usage(request, final("No supporting evidence found."))

        if "read" in available and "read" not in called:
            return with_usage(
                request, tool_calls({"name": "read", "args": {"path": hits[0]["path"]}})
            )

        read: dict[str, Any] = next((m["result"] for m in results if m["name"] == "read"), {})
        return with_usage(request, final(_first_content_line(read.get("text", ""))))


MODELS: dict[str, Model] = {"deterministic-v1": DeterministicModel()}


def build_model(name: str) -> Model:
    try:
        return MODELS[name]
    except KeyError:
        raise LedgerError(MODEL_UNKNOWN, name) from None
