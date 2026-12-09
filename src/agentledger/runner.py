"""Executing a run and writing its directory."""

from __future__ import annotations

from contextlib import ExitStack
from pathlib import Path
from typing import Any

from .agent import Agent, AgentSpec
from .attribution import attribute
from .budget import BudgetLedger
from .canonical import digest, sha256_hex
from .errors import CONFIG_INVALID, RUN_EXISTS, LedgerError
from .gates import Policy
from .manifest import RUN_SCHEMA, RunManifest, write_inputs, write_manifest, write_receipt
from .mcp import MCPClient, MCPTool
from .models import build_model
from .oracle import Oracle, evaluate
from .providers import build_provider, redact_provider
from .store import BlobStore
from .tape import TapeReader, TapeWriter
from .tools import build_registry


def snapshot_workspace(workspace: Path) -> dict[str, Any]:
    """Digest every workspace file so that a changed corpus changes the frozen inputs."""
    files: dict[str, str] = {}
    if workspace.is_dir():
        for path in sorted(workspace.rglob("*")):
            if path.is_file():
                relative = path.relative_to(workspace).as_posix()
                files[relative] = sha256_hex(path.read_bytes())
    return {"files": files}


def assemble_run(
    out_dir: Path,
    inputs: dict[str, Any],
    outcome: dict[str, Any],
    artifacts: dict[str, str],
    usage: dict[str, int],
) -> RunManifest:
    """Derive verdict and attribution from the recorded tape, then seal the run."""
    out_dir = Path(out_dir)
    entries = TapeReader(out_dir / "tape.jsonl").verify()
    oracle = Oracle.from_json(inputs["oracle"]) if inputs.get("oracle") else None
    verdict = evaluate(oracle, outcome, entries)
    attribution = attribute(outcome, verdict, entries)

    inputs_digest = digest(inputs)
    manifest = RunManifest(
        schema=RUN_SCHEMA,
        run_id=inputs_digest[:16],
        inputs=inputs,
        inputs_digest=inputs_digest,
        tape_head=entries[-1].entry_digest if entries else "0" * 64,
        tape_length=len(entries),
        artifacts=artifacts,
        outcome=outcome,
        usage=usage,
        verdict=verdict,
        attribution=attribution.to_json(),
    )
    write_manifest(out_dir, manifest)
    write_receipt(out_dir, manifest)
    return manifest


def execute_run(
    config: dict[str, Any],
    out_dir: Path,
    base_dir: Path | None = None,
    model: Any | None = None,
) -> dict[str, Any]:
    base = Path(base_dir) if base_dir is not None else Path.cwd()
    out_dir = Path(out_dir)
    if out_dir.exists():
        raise LedgerError(RUN_EXISTS, str(out_dir))
    if "agent" not in config or "task" not in config:
        raise LedgerError(CONFIG_INVALID, "config requires 'agent' and 'task'")

    spec = AgentSpec.from_json(config["agent"])
    task = config["task"]
    workspace = (base / config.get("workspace", ".")).resolve()
    oracle = Oracle.from_json(config["oracle"]) if config.get("oracle") else None
    policy = Policy.from_json(config.get("policy"))
    budget = BudgetLedger.from_json(config.get("budget"))
    provider = config.get("provider")

    with ExitStack() as stack:
        registry = build_registry(workspace)
        for server in config.get("mcp_servers", []):
            client = stack.enter_context(MCPClient(server["command"], cwd=base))
            client.initialize()
            for tool_spec in client.list_tools():
                registry.register(MCPTool(client, tool_spec))

        model = (
            model
            if model is not None
            else (build_provider(provider) if provider else build_model(spec.model))
        )
        inputs = {
            "agent": spec.to_json(),
            "task": task,
            "tools": registry.specs(spec.tools),
            "workspace": snapshot_workspace(workspace),
            "oracle": oracle.to_json() if oracle else None,
            "policy": policy.to_json(),
            "budget": budget.limits_json(),
            "provider": redact_provider(provider) if provider else None,
        }

        out_dir.mkdir(parents=True)
        write_inputs(out_dir, inputs)

        tape = TapeWriter(out_dir / "tape.jsonl")
        agent = Agent(spec, model, registry, tape, policy, budget)
        outcome = agent.run(task)
        usage = budget.usage_json()

    artifacts: dict[str, str] = {}
    if outcome.get("answer"):
        blobs = BlobStore(out_dir / "artifacts")
        artifacts["answer"] = blobs.put(outcome["answer"].encode("utf-8"))

    manifest = assemble_run(out_dir, inputs, outcome, artifacts, usage)

    return {
        "status": outcome["status"],
        "run_id": manifest.run_id,
        "manifest_digest": manifest.manifest_digest(),
        "verdict": manifest.verdict["status"],
        "attribution": manifest.attribution["cause"],
        "run_dir": out_dir.as_posix(),
    }
