from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from agentledger import providers
from agentledger.errors import PROVIDER_CREDENTIALS_MISSING, LedgerError
from agentledger.providers import OpenAICompatibleModel
from agentledger.runner import execute_run

REQUEST = {
    "system": "be helpful",
    "messages": [{"role": "user", "content": "what is the ttl"}],
    "tools": [{"name": "search", "description": "search", "args": {"query": "string"}}],
    "step": 0,
}


def test_request_is_converted_and_tool_calls_are_parsed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TEST_KEY", "sk-secret")
    captured: dict[str, Any] = {}

    def transport(url: str, headers: dict[str, str], payload: dict[str, Any]) -> dict[str, Any]:
        captured.update(url=url, headers=headers, payload=payload)
        return {
            "choices": [
                {
                    "message": {
                        "tool_calls": [
                            {
                                "id": "c1",
                                "type": "function",
                                "function": {
                                    "name": "search",
                                    "arguments": '{"query":"ttl"}',
                                },
                            }
                        ]
                    }
                }
            ],
            "usage": {"prompt_tokens": 11, "completion_tokens": 3},
        }

    model = OpenAICompatibleModel(
        "gpt-x", base_url="https://example.test/v1", api_key_env="TEST_KEY", transport=transport
    )
    response = model.complete(REQUEST)

    assert response["calls"] == [{"name": "search", "args": {"query": "ttl"}}]
    assert response["usage"] == {"input_tokens": 11, "output_tokens": 3}
    assert captured["url"] == "https://example.test/v1/chat/completions"
    assert captured["headers"]["Authorization"] == "Bearer sk-secret"
    parameters = captured["payload"]["tools"][0]["function"]["parameters"]
    assert parameters["properties"] == {"query": {"type": "string"}}


def test_final_answer_is_parsed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TEST_KEY", "sk-secret")

    def transport(*_: Any) -> dict[str, Any]:
        return {"choices": [{"message": {"content": "300 seconds"}}]}

    model = OpenAICompatibleModel("gpt-x", api_key_env="TEST_KEY", transport=transport)

    assert model.complete(REQUEST)["answer"] == "300 seconds"


def test_missing_credential_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("TEST_KEY", raising=False)
    model = OpenAICompatibleModel("gpt-x", api_key_env="TEST_KEY", transport=lambda *_: {})

    with pytest.raises(LedgerError) as excinfo:
        model.complete(REQUEST)
    assert excinfo.value.code == PROVIDER_CREDENTIALS_MISSING


def test_credential_never_reaches_the_run_directory(
    tmp_path: Path,
    workspace: Path,
    make_config: Callable[..., dict[str, Any]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    secret = "sk-super-secret-value"
    monkeypatch.setenv("TEST_KEY", secret)
    monkeypatch.setattr(
        providers,
        "_http_transport",
        lambda *_: {"choices": [{"message": {"content": "300 seconds"}}]},
    )
    config = make_config(
        agent={**make_config()["agent"], "model": "gpt-x", "tools": []},
        provider={
            "type": "openai",
            "model": "gpt-x",
            "base_url": "https://example.test/v1",
            "api_key_env": "TEST_KEY",
        },
    )
    execute_run(config, tmp_path / "run", base_dir=tmp_path)

    written = [path.read_bytes() for path in (tmp_path / "run").rglob("*") if path.is_file()]
    assert all(secret.encode() not in blob for blob in written)
