"""MCP client: tools served over stdio JSON-RPC become AgentLedger tools.

Only the subset an agent needs is implemented -- initialize, tools/list, tools/call --
and every call still goes through the tape, so an MCP-backed run replays without the
server running.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

from .errors import MCP_PROTOCOL_ERROR, MCP_SERVER_FAILED, LedgerError

PROTOCOL_VERSION = "2025-06-18"
CLIENT_INFO = {"name": "agentledger", "version": "0.1.0"}


class MCPClient:
    """Newline-delimited JSON-RPC 2.0 over a child process's stdin and stdout."""

    def __init__(self, command: list[str], cwd: Path | None = None, timeout: float = 30.0) -> None:
        self.command = list(command)
        self.cwd = cwd
        self.timeout = timeout
        self._process: subprocess.Popen[str] | None = None
        self._next_id = 0

    def __enter__(self) -> MCPClient:
        try:
            self._process = subprocess.Popen(
                self.command,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                text=True,
                encoding="utf-8",
                bufsize=1,
                cwd=self.cwd,
            )
        except OSError as exc:
            raise LedgerError(MCP_SERVER_FAILED, f"{self.command[0]}: {exc}") from None
        return self

    def __exit__(self, *_: object) -> None:
        if self._process is not None:
            self._process.stdin.close() if self._process.stdin else None
            self._process.terminate()
            self._process.wait(timeout=self.timeout)
            self._process = None

    def _send(self, message: dict[str, Any]) -> None:
        if self._process is None or self._process.stdin is None:
            raise LedgerError(MCP_SERVER_FAILED, "client is not open")
        self._process.stdin.write(json.dumps(message) + "\n")
        self._process.stdin.flush()

    def _request(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        self._next_id += 1
        request_id = self._next_id
        self._send(
            {
                "jsonrpc": "2.0",
                "id": request_id,
                "method": method,
                "params": params or {},
            }
        )
        return self._read(request_id)

    def _read(self, request_id: int) -> dict[str, Any]:
        if self._process is None or self._process.stdout is None:
            raise LedgerError(MCP_SERVER_FAILED, "client is not open")
        while True:
            line = self._process.stdout.readline()
            if not line:
                raise LedgerError(MCP_SERVER_FAILED, "server closed the connection")
            try:
                message = json.loads(line)
            except json.JSONDecodeError:
                continue
            if message.get("id") != request_id:
                continue
            if "error" in message:
                error = message["error"]
                raise LedgerError(MCP_PROTOCOL_ERROR, f"{method_of(message)}: {error}")
            result: dict[str, Any] = message.get("result", {})
            return result

    def initialize(self) -> dict[str, Any]:
        result = self._request(
            "initialize",
            {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {},
                "clientInfo": CLIENT_INFO,
            },
        )
        self._send({"jsonrpc": "2.0", "method": "notifications/initialized"})
        return result

    def list_tools(self) -> list[dict[str, Any]]:
        return list(self._request("tools/list").get("tools", []))

    def call_tool(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        return self._request("tools/call", {"name": name, "arguments": arguments})


def method_of(message: dict[str, Any]) -> str:
    return str(message.get("error", {}).get("message", "unknown error"))


class MCPTool:
    """Adapts one MCP tool to the AgentLedger tool protocol."""

    def __init__(self, client: MCPClient, spec: dict[str, Any]) -> None:
        self.client = client
        self.spec = spec
        self.name = spec["name"]

    def schema(self) -> dict[str, Any]:
        properties = (self.spec.get("inputSchema") or {}).get("properties", {})
        return {
            "name": self.name,
            "description": self.spec.get("description", ""),
            "args": {name: value.get("type", "string") for name, value in properties.items()},
        }

    def call(self, args: dict[str, Any]) -> dict[str, Any]:
        result = self.client.call_tool(self.name, args)
        text = "\n".join(
            block.get("text", "")
            for block in result.get("content", [])
            if block.get("type") == "text"
        )
        if result.get("isError"):
            return {"error": "MCP_TOOL_ERROR", "detail": text}
        return {"text": text}
