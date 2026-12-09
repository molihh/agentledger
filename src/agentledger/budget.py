"""Budget ledger.

Caps are hard: the ledger refuses the charge rather than reporting an overrun after the
fact, and the refusal is what stops the run.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .errors import BUDGET_EXCEEDED, LedgerError


@dataclass
class BudgetLedger:
    max_model_calls: int | None = None
    max_tool_calls: int | None = None
    max_tokens: int | None = None
    model_calls: int = 0
    tool_calls: int = 0
    tokens: int = 0

    @classmethod
    def from_json(cls, data: dict[str, Any] | None) -> BudgetLedger:
        if not data:
            return cls()
        return cls(
            max_model_calls=data.get("max_model_calls"),
            max_tool_calls=data.get("max_tool_calls"),
            max_tokens=data.get("max_tokens"),
        )

    def limits_json(self) -> dict[str, Any]:
        return {
            "max_model_calls": self.max_model_calls,
            "max_tool_calls": self.max_tool_calls,
            "max_tokens": self.max_tokens,
        }

    def usage_json(self) -> dict[str, int]:
        return {
            "model_calls": self.model_calls,
            "tool_calls": self.tool_calls,
            "tokens": self.tokens,
        }

    def charge_model(self) -> None:
        if self.max_model_calls is not None and self.model_calls >= self.max_model_calls:
            raise LedgerError(BUDGET_EXCEEDED, f"model calls {self.max_model_calls}")
        self.model_calls += 1

    def charge_tool(self) -> None:
        if self.max_tool_calls is not None and self.tool_calls >= self.max_tool_calls:
            raise LedgerError(BUDGET_EXCEEDED, f"tool calls {self.max_tool_calls}")
        self.tool_calls += 1

    def charge_tokens(self, count: int) -> None:
        if self.max_tokens is not None and self.tokens + count > self.max_tokens:
            raise LedgerError(BUDGET_EXCEEDED, f"tokens {self.max_tokens}")
        self.tokens += count
