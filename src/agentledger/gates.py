"""Policy gates.

A gate refuses before the call happens. The refusal is written to the tape as a control
entry, so an audit of the run shows what was blocked rather than silently omitting it.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .errors import GATE_REFUSED, LedgerError


@dataclass(frozen=True)
class Policy:
    allowed_tools: tuple[str, ...] | None = None
    allowed_models: tuple[str, ...] | None = None

    @classmethod
    def from_json(cls, data: dict[str, Any] | None) -> Policy:
        if not data:
            return cls()
        return cls(
            allowed_tools=tuple(data["allowed_tools"]) if data.get("allowed_tools") else None,
            allowed_models=tuple(data["allowed_models"]) if data.get("allowed_models") else None,
        )

    def to_json(self) -> dict[str, Any]:
        return {
            "allowed_tools": list(self.allowed_tools) if self.allowed_tools else None,
            "allowed_models": list(self.allowed_models) if self.allowed_models else None,
        }

    def check_model(self, name: str) -> None:
        if self.allowed_models is not None and name not in self.allowed_models:
            raise LedgerError(GATE_REFUSED, f"model {name}")

    def check_tool(self, name: str) -> None:
        if self.allowed_tools is not None and name not in self.allowed_tools:
            raise LedgerError(GATE_REFUSED, f"tool {name}")
