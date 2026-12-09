"""Live model providers.

Only the OpenAI-compatible chat-completions shape is implemented, because that covers
OpenAI, DeepSeek, vLLM, Ollama and most gateways. The transport is injectable so that the
adapter can be tested without a network, and the credential is read from the environment
only -- it never reaches a config, an input record, a tape entry or an artifact.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from collections.abc import Callable
from typing import Any

from .canonical import canonical_json
from .errors import PROVIDER_CREDENTIALS_MISSING, PROVIDER_ERROR, LedgerError
from .models import Model, final, tool_calls, with_usage

Transport = Callable[[str, dict[str, str], dict[str, Any]], dict[str, Any]]


def _http_transport(url: str, headers: dict[str, str], payload: dict[str, Any]) -> dict[str, Any]:
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", **headers},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            parsed: dict[str, Any] = json.loads(response.read().decode("utf-8"))
            return parsed
    except urllib.error.HTTPError as exc:
        raise LedgerError(PROVIDER_ERROR, f"HTTP {exc.code}") from None
    except urllib.error.URLError as exc:
        raise LedgerError(
            PROVIDER_ERROR, exc.reason if isinstance(exc.reason, str) else "unreachable"
        ) from None


def _tool_schema(spec: dict[str, Any]) -> dict[str, Any]:
    properties = {name: {"type": kind} for name, kind in spec.get("args", {}).items()}
    return {
        "type": "function",
        "function": {
            "name": spec["name"],
            "description": spec.get("description", ""),
            "parameters": {
                "type": "object",
                "properties": properties,
                "required": list(properties),
            },
        },
    }


class OpenAICompatibleModel:
    """Adapter from the AgentLedger request shape to OpenAI chat completions."""

    def __init__(
        self,
        model: str,
        *,
        base_url: str = "https://api.openai.com/v1",
        api_key_env: str = "OPENAI_API_KEY",
        transport: Transport | None = None,
    ) -> None:
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.api_key_env = api_key_env
        self._transport = transport or _http_transport

    def complete(self, request: dict[str, Any]) -> dict[str, Any]:
        key = os.environ.get(self.api_key_env)
        if not key:
            raise LedgerError(PROVIDER_CREDENTIALS_MISSING, self.api_key_env)

        payload: dict[str, Any] = {
            "model": self.model,
            "messages": self._messages(request),
            "temperature": 0,
        }
        if request["tools"]:
            payload["tools"] = [_tool_schema(spec) for spec in request["tools"]]

        data = self._transport(
            f"{self.base_url}/chat/completions",
            {"Authorization": f"Bearer {key}"},
            payload,
        )
        return self._parse(request, data)

    def _messages(self, request: dict[str, Any]) -> list[dict[str, Any]]:
        messages: list[dict[str, Any]] = [{"role": "system", "content": request["system"]}]
        for index, message in enumerate(request["messages"]):
            role = message["role"]
            if role == "user":
                messages.append({"role": "user", "content": message["content"]})
            elif role == "assistant":
                call = message["tool_call"]
                messages.append(
                    {
                        "role": "assistant",
                        "tool_calls": [
                            {
                                "id": f"call_{index}",
                                "type": "function",
                                "function": {
                                    "name": call["name"],
                                    "arguments": canonical_json(call.get("args", {})),
                                },
                            }
                        ],
                    }
                )
            else:
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": f"call_{index - 1}",
                        "content": canonical_json(message["result"]),
                    }
                )
        return messages

    def _parse(self, request: dict[str, Any], data: dict[str, Any]) -> dict[str, Any]:
        try:
            message = data["choices"][0]["message"]
        except (KeyError, IndexError, TypeError):
            raise LedgerError(PROVIDER_ERROR, "malformed completion response") from None

        if message.get("tool_calls"):
            calls = [
                {
                    "name": call["function"]["name"],
                    "args": json.loads(call["function"].get("arguments") or "{}"),
                }
                for call in message["tool_calls"]
            ]
            response = tool_calls(*calls)
        else:
            response = final(message.get("content") or "")

        usage = data.get("usage") or {}
        if usage:
            response = {
                **response,
                "usage": {
                    "input_tokens": int(usage.get("prompt_tokens", 0)),
                    "output_tokens": int(usage.get("completion_tokens", 0)),
                },
            }
            return response
        return with_usage(request, response)


def build_provider(config: dict[str, Any]) -> Model:
    kind = config.get("type", "openai")
    if kind != "openai":
        raise LedgerError(PROVIDER_ERROR, f"unsupported provider type {kind!r}")
    return OpenAICompatibleModel(
        config["model"],
        base_url=config.get("base_url", "https://api.openai.com/v1"),
        api_key_env=config.get("api_key_env", "OPENAI_API_KEY"),
    )


def redact_provider(config: dict[str, Any]) -> dict[str, Any]:
    """The provenance record frozen into inputs: never the credential."""
    return {
        "type": config.get("type", "openai"),
        "model": config["model"],
        "base_url": config.get("base_url", "https://api.openai.com/v1"),
        "api_key_env": config.get("api_key_env", "OPENAI_API_KEY"),
    }
