from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

DOCS = {
    "cache.md": "# Cache\nThe cache TTL is 300 seconds.\n",
    "retry.md": "# Retry\nRetries use exponential backoff with jitter.\n",
    "billing.md": "# Billing\nInvoices are issued monthly.\n",
}

AGENT = {
    "name": "docs-researcher",
    "system_prompt": "Answer only from retrieved evidence.",
    "model": "deterministic-v1",
    "tools": ["search", "read"],
    "max_steps": 6,
}

ORACLE = {
    "task_id": "q1",
    "expected_answer": "300 seconds",
    "required_evidence": ["cache.md"],
}


@pytest.fixture
def workspace(tmp_path: Path) -> Path:
    root = tmp_path / "docs"
    root.mkdir()
    for name, text in DOCS.items():
        (root / name).write_text(text, encoding="utf-8")
    return root


@pytest.fixture
def make_config() -> Callable[..., dict[str, Any]]:
    def _make(**overrides: Any) -> dict[str, Any]:
        config: dict[str, Any] = {
            "agent": dict(AGENT),
            "task": {"id": "q1", "question": "What is the cache TTL?"},
            "workspace": "docs",
            "oracle": dict(ORACLE),
        }
        config.update(overrides)
        return config

    return _make


@pytest.fixture
def config(make_config: Callable[..., dict[str, Any]]) -> dict[str, Any]:
    return make_config()
