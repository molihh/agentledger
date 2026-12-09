"""Benchmark scenarios.

Each scenario fixes a corpus, a task, an oracle and at most one injected fault. The
expected cause follows from the construction, not from running the attribution engine.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from agentledger.attribution import (
    BUDGET_EXCEEDED,
    GATE_REFUSED,
    MODEL_ERROR,
    NONE,
    PROMPT_DEFECT,
    RETRIEVAL_MISS,
    TOOL_ERROR,
    UNKNOWN,
)

from .scripted import ScriptedModel, answer, call

CORPUS = {
    "cache.md": "# Cache\nThe cache TTL is 300 seconds.\n",
    "retry.md": "# Retry\nRetries use exponential backoff with jitter.\n",
    "billing.md": "# Billing\nInvoices are issued monthly.\n",
}

QUESTIONS = {
    "cache": {
        "question": "What is the cache TTL?",
        "expected": "300 seconds",
        "evidence": "cache.md",
        "wrong": "900 seconds",
    },
    "retry": {
        "question": "How does the retry policy back off?",
        "expected": "exponential backoff",
        "evidence": "retry.md",
        "wrong": "linear backoff",
    },
    "billing": {
        "question": "When are invoices issued?",
        "expected": "monthly",
        "evidence": "billing.md",
        "wrong": "weekly",
    },
}

FAULTS = (
    "none",
    "retrieval_miss",
    "model_error",
    "prompt_defect",
    "budget",
    "gate",
    "tool_error",
    "no_oracle",
)

FAULT_CAUSE = {
    "none": NONE,
    "retrieval_miss": RETRIEVAL_MISS,
    "model_error": MODEL_ERROR,
    "prompt_defect": PROMPT_DEFECT,
    "budget": BUDGET_EXCEEDED,
    "gate": GATE_REFUSED,
    "tool_error": TOOL_ERROR,
    "no_oracle": UNKNOWN,
}


@dataclass(frozen=True)
class Scenario:
    name: str
    topic: str
    fault: str
    corpus: dict[str, str] = field(default_factory=lambda: dict(CORPUS))

    @property
    def cause(self) -> str:
        return FAULT_CAUSE[self.fault]


def materialise(scenario: Scenario, root: Path) -> tuple[dict[str, Any], Any]:
    """Write the corpus and return the run config plus an optional scripted model."""
    corpus_dir = root / scenario.name / "docs"
    corpus_dir.mkdir(parents=True, exist_ok=True)
    for name, text in scenario.corpus.items():
        (corpus_dir / name).write_text(text, encoding="utf-8")

    topic = QUESTIONS[scenario.topic]
    agent = {
        "name": "docs-researcher",
        "system_prompt": "Answer only from retrieved evidence.",
        "model": "deterministic-v1",
        "tools": ["search", "read"],
        "max_steps": 6,
    }
    oracle: dict[str, Any] | None = {
        "task_id": scenario.name,
        "expected_answer": topic["expected"],
        "required_evidence": [topic["evidence"]],
    }
    policy: dict[str, Any] | None = None
    budget: dict[str, Any] | None = None
    model: Any = None

    if scenario.fault == "retrieval_miss":
        oracle = {**oracle, "required_evidence": ["absent.md"], "expected_answer": ""}
    elif scenario.fault == "model_error":
        oracle = {**oracle, "expected_answer": topic["wrong"]}
    elif scenario.fault == "prompt_defect":
        agent = {**agent, "max_steps": 1}
    elif scenario.fault == "budget":
        budget = {"max_model_calls": 1}
    elif scenario.fault == "gate":
        policy = {"allowed_tools": ["search"]}
    elif scenario.fault == "tool_error":
        model = ScriptedModel(
            (
                call("read", path="absent.md"),
                answer("I could not read the document."),
            )
        )
    elif scenario.fault == "no_oracle":
        oracle = None

    config = {
        "agent": agent,
        "task": {"id": scenario.name, "question": topic["question"]},
        "workspace": "docs",
        "oracle": oracle,
        "policy": policy,
        "budget": budget,
    }
    return config, model


SCENARIOS: tuple[Scenario, ...] = tuple(
    Scenario(name=f"{topic}-{fault}", topic=topic, fault=fault)
    for topic in QUESTIONS
    for fault in FAULTS
)
