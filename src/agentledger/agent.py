"""The agent loop. Every model call, tool call and control decision is written to the
tape before it takes effect."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from .budget import BudgetLedger
from .errors import BUDGET_EXCEEDED, GATE_REFUSED, MODEL_RESPONSE_INVALID, LedgerError
from .gates import Policy
from .models import Model
from .tape import CONTROL, MODEL_CALL, TOOL_CALL, TapeWriter
from .tools import ToolRegistry

ANSWERED = "ANSWERED"
STEP_LIMIT = "STEP_LIMIT"
GATE_REFUSED_STATUS = "GATE_REFUSED"
BUDGET_EXCEEDED_STATUS = "BUDGET_EXCEEDED"


@dataclass(frozen=True)
class AgentSpec:
    name: str
    system_prompt: str
    model: str
    tools: tuple[str, ...]
    max_steps: int

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> AgentSpec:
        try:
            return cls(
                name=data["name"],
                system_prompt=data["system_prompt"],
                model=data["model"],
                tools=tuple(data["tools"]),
                max_steps=int(data["max_steps"]),
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise LedgerError("CONFIG_INVALID", f"agent: {exc}") from exc

    def to_json(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "system_prompt": self.system_prompt,
            "model": self.model,
            "tools": list(self.tools),
            "max_steps": self.max_steps,
        }


class Agent:
    def __init__(
        self,
        spec: AgentSpec,
        model: Model,
        registry: ToolRegistry,
        tape: TapeWriter,
        policy: Policy | None = None,
        budget: BudgetLedger | None = None,
    ) -> None:
        self.spec = spec
        self.model = model
        self.registry = registry
        self.tape = tape
        self.policy = policy if policy is not None else Policy()
        self.budget = budget if budget is not None else BudgetLedger()

    def run(self, task: dict[str, Any]) -> dict[str, Any]:
        try:
            return self._loop(task)
        except LedgerError as exc:
            if exc.code == BUDGET_EXCEEDED:
                return {
                    "status": BUDGET_EXCEEDED_STATUS,
                    "answer": "",
                    "steps": self.budget.model_calls,
                    "detail": exc.detail,
                }
            raise

    def _loop(self, task: dict[str, Any]) -> dict[str, Any]:
        messages: list[dict[str, Any]] = [{"role": "user", "content": task["question"]}]
        for step in range(self.spec.max_steps):
            if not self._gate(
                "model", self.spec.model, lambda: self.policy.check_model(self.spec.model)
            ):
                return {
                    "status": GATE_REFUSED_STATUS,
                    "answer": "",
                    "steps": self.budget.model_calls,
                }
            self._charge("model", self.budget.charge_model)
            request = {
                "system": self.spec.system_prompt,
                "messages": messages,
                "tools": self.registry.specs(self.spec.tools),
                "step": step,
            }
            response = self._model_call(request)

            if response.get("type") == "final":
                return {
                    "status": ANSWERED,
                    "answer": response.get("answer", ""),
                    "steps": step + 1,
                }
            if response.get("type") != "tool_calls":
                raise LedgerError(MODEL_RESPONSE_INVALID, str(response.get("type")))

            for call in response.get("calls", []):
                result = self._tool_call(call)
                messages.append({"role": "assistant", "tool_call": call})
                messages.append({"role": "tool", "name": call.get("name", ""), "result": result})
        return {"status": STEP_LIMIT, "answer": "", "steps": self.spec.max_steps}

    def _model_call(self, request: dict[str, Any]) -> dict[str, Any]:
        output = self.model.complete(request)
        self.tape.append(MODEL_CALL, self.spec.model, request, output)
        usage = output.get("usage") or {}
        total = int(usage.get("input_tokens", 0)) + int(usage.get("output_tokens", 0))
        if total:
            self._charge("tokens", lambda: self.budget.charge_tokens(total))
        return output

    def _tool_call(self, call: dict[str, Any]) -> dict[str, Any]:
        name = str(call.get("name", ""))
        args = call.get("args", {})
        payload = {"name": name, "args": args}
        if not self._gate("tool", name, lambda: self.policy.check_tool(name)):
            result: dict[str, Any] = {"error": GATE_REFUSED, "detail": name}
        else:
            self._charge("tool", self.budget.charge_tool)
            try:
                result = self.registry.get(name).call(args)
            except LedgerError as exc:
                result = {"error": exc.code, "detail": exc.detail}
        self.tape.append(TOOL_CALL, name, payload, result)
        return result

    def _gate(self, target: str, name: str, check: Callable[[], None]) -> bool:
        try:
            check()
            return True
        except LedgerError as exc:
            self.tape.append(
                CONTROL,
                "gate",
                {"target": target, "name": name},
                {"decision": "REFUSED", "code": exc.code, "detail": exc.detail},
            )
            return False

    def _charge(self, target: str, charge: Callable[[], None]) -> None:
        try:
            charge()
        except LedgerError as exc:
            self.tape.append(
                CONTROL,
                "budget",
                {"target": target},
                {"decision": "REFUSED", "code": exc.code, "detail": exc.detail},
            )
            raise
