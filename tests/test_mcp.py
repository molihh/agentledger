from __future__ import annotations

import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

from agentledger.mcp import MCPClient, MCPTool
from agentledger.replay import replay_run
from agentledger.runner import execute_run

SERVER = Path(__file__).parent / "fake_mcp_server.py"


def test_client_lists_and_calls_tools() -> None:
    with MCPClient([sys.executable, str(SERVER)]) as client:
        client.initialize()
        tools = client.list_tools()
        assert [tool["name"] for tool in tools] == ["echo"]

        tool = MCPTool(client, tools[0])
        assert tool.schema()["args"] == {"text": "string"}
        assert tool.call({"text": "hi"}) == {"text": "hi"}


def test_mcp_backed_run_replays_without_the_server(
    tmp_path: Path, workspace: Path, make_config: Callable[..., dict[str, Any]]
) -> None:
    config = make_config(
        agent={
            "name": "mcp-agent",
            "system_prompt": "",
            "model": "deterministic-v1",
            "tools": ["echo"],
            "max_steps": 3,
        },
        oracle=None,
        mcp_servers=[{"command": [sys.executable, str(SERVER)]}],
    )
    execute_run(config, tmp_path / "run", base_dir=tmp_path)

    report = replay_run(tmp_path / "run", tmp_path / "replay")
    assert report["status"] == "IDENTICAL"
