# Extending AgentLedger

## Add a tool

Implement the protocol and register it. A tool is anything with `name`, `schema()` and
`call(args)`:

```python
from agentledger.tools import ToolRegistry


class HttpStatus:
    name = "http_status"

    def __init__(self, base_url: str) -> None:
        self.base_url = base_url

    def schema(self) -> dict:
        return {
            "name": self.name,
            "description": "Fetch a status page.",
            "args": {"path": "string"},
        }

    def call(self, args: dict) -> dict:
        return {"status": 200, "path": args["path"]}


registry = ToolRegistry()
registry.register(HttpStatus("https://example.test"))
```

The schema is frozen into `inputs.json`, so replay reproduces your tool's contract
exactly and never calls it.

Tools must not raise for expected failures. Return `{"error": "CODE", "detail": "..."}`
so the failure is recorded on the tape and attributed as `TOOL_ERROR`. Raise
`LedgerError` only for policy violations such as a path escape.

## Add a model

Implement `complete(request) -> dict` and either register it in `models.MODELS` or pass
it to `execute_run(config, out_dir, model=...)`.

A response is either `{"type": "tool_calls", "calls": [{"name", "args"}]}` or
`{"type": "final", "answer": str}`, optionally with
`"usage": {"input_tokens": int, "output_tokens": int}` so budget accounting works.

## Use a live provider

```json
{
  "provider": {
    "type": "openai",
    "model": "gpt-4o-mini",
    "base_url": "https://api.openai.com/v1",
    "api_key_env": "OPENAI_API_KEY"
  }
}
```

The credential is read from the environment only. It never appears in a config, in
`inputs.json`, on the tape, or in an artifact — there is a test that asserts this.

## Use MCP tools

```json
{
  "mcp_servers": [
    {"command": ["npx", "-y", "@modelcontextprotocol/server-filesystem", "/data"]}
  ]
}
```

Each server is started, initialised and its tools are registered by their MCP names.
List the ones the agent may use in `agent.tools`. A name collision with a built-in tool
is refused rather than silently shadowed. Replay does not need the server running.

## Add an attribution rule

`attribution.attribute` is a pure function of `(outcome, verdict, entries)`. Add a rule
by inserting it in the precedence list in `attribution.py` and returning an
`Attribution` that cites the tape entries supporting it. A rule that cannot cite
evidence should return `UNKNOWN` and let a human adjudicate.

If you add a cause, extend `attribution.CAUSES` so adjudication can reference it, and
add scenarios to `benchmark/scenarios.py` so the benchmark covers it.
