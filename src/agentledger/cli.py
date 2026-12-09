"""Command line interface."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from .adjudication import ACCEPT_MACHINE, OVERRIDE, adjudicate, effective_cause
from .attribution import Attribution
from .diff import diff_runs
from .errors import LedgerError
from .manifest import load_manifest, read_json
from .replay import replay_run
from .runner import execute_run
from .suite import record_case, run_suite
from .tape import TapeReader
from .verify import verify_run


def _inspect(run_dir: Path) -> dict[str, Any]:
    manifest = load_manifest(run_dir)
    entries = TapeReader(Path(run_dir) / "tape.jsonl").verify()
    return {
        "run_id": manifest.run_id,
        "manifest_digest": manifest.manifest_digest(),
        "outcome": manifest.outcome,
        "verdict": manifest.verdict,
        "attribution": manifest.attribution,
        "usage": manifest.usage,
        "artifacts": manifest.artifacts,
        "tape": [
            {"seq": entry.seq, "kind": entry.kind, "name": entry.name, "digest": entry.entry_digest}
            for entry in entries
        ],
    }


def _attribution(run_dir: Path) -> dict[str, Any]:
    manifest = load_manifest(run_dir)
    machine = Attribution(
        cause=manifest.attribution["cause"],
        confidence=manifest.attribution["confidence"],
        evidence=tuple(manifest.attribution["evidence"]),
        rationale=manifest.attribution["rationale"],
    )
    task_id = str(manifest.inputs["task"].get("id", ""))
    return {
        "task_id": task_id,
        "verdict": manifest.verdict["status"],
        "machine": manifest.attribution,
        "effective": effective_cause(run_dir, task_id, machine),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="ledger")
    commands = parser.add_subparsers(dest="command", required=True)

    run_parser = commands.add_parser("run", help="execute an agent run and record it")
    run_parser.add_argument("--config", type=Path, required=True)
    run_parser.add_argument("--out", type=Path, required=True)

    replay_parser = commands.add_parser("replay", help="re-execute a run from its tape")
    replay_parser.add_argument("--run", type=Path, required=True)
    replay_parser.add_argument("--out", type=Path, required=True)

    verify_parser = commands.add_parser("verify", help="verify a run against its trust root")
    verify_parser.add_argument("--run", type=Path, required=True)
    verify_parser.add_argument("--receipt", type=Path, default=None)

    diff_parser = commands.add_parser("diff", help="find the first divergence between two runs")
    diff_parser.add_argument("left", type=Path)
    diff_parser.add_argument("right", type=Path)

    inspect_parser = commands.add_parser("inspect", help="summarise a run")
    inspect_parser.add_argument("--run", type=Path, required=True)

    attribution_parser = commands.add_parser(
        "attribution", help="show machine and human attribution"
    )
    attribution_parser.add_argument("--run", type=Path, required=True)

    adjudicate_parser = commands.add_parser(
        "adjudicate", help="record a human attribution decision"
    )
    adjudicate_parser.add_argument("--run", type=Path, required=True)
    adjudicate_parser.add_argument("--task", required=True)
    adjudicate_parser.add_argument("--decision", required=True, choices=[ACCEPT_MACHINE, OVERRIDE])
    adjudicate_parser.add_argument("--reviewer", required=True)
    adjudicate_parser.add_argument("--rationale", required=True)
    adjudicate_parser.add_argument("--cause", default=None)

    suite_parser = commands.add_parser("suite", help="golden-run regression suites")
    suite_commands = suite_parser.add_subparsers(dest="suite_command", required=True)
    suite_record = suite_commands.add_parser("record")
    suite_record.add_argument("--suite", type=Path, required=True)
    suite_record.add_argument("--name", required=True)
    suite_record.add_argument("--run", type=Path, required=True)
    suite_run = suite_commands.add_parser("run")
    suite_run.add_argument("--suite", type=Path, required=True)
    suite_run.add_argument("--work", type=Path, required=True)

    eval_parser = commands.add_parser(
        "eval", help="evaluate a task set and report reliability metrics"
    )
    eval_parser.add_argument("--tasks", type=Path, required=True)
    eval_parser.add_argument("--config", type=Path, required=True)
    eval_parser.add_argument("--out", type=Path, required=True)
    eval_parser.add_argument("--base", type=Path, default=None)
    eval_parser.add_argument("--repeats", type=int, default=1)
    eval_parser.add_argument("--compare", type=Path, default=None)

    args = parser.parse_args(argv)

    try:
        if args.command == "run":
            result = execute_run(read_json(args.config), args.out, base_dir=args.config.parent)
        elif args.command == "replay":
            result = replay_run(args.run, args.out)
        elif args.command == "verify":
            result = verify_run(args.run, args.receipt)
        elif args.command == "diff":
            result = diff_runs(args.left, args.right)
        elif args.command == "inspect":
            result = _inspect(args.run)
        elif args.command == "attribution":
            result = _attribution(args.run)
        elif args.command == "adjudicate":
            result = adjudicate(
                args.run,
                task_id=args.task,
                decision=args.decision,
                reviewer=args.reviewer,
                rationale=args.rationale,
                cause=args.cause,
            )
        elif args.command == "eval":
            from .eval import compare_reports, evaluate_tasks, load_tasks

            base = args.base if args.base is not None else args.config.parent
            result = evaluate_tasks(
                load_tasks(args.tasks),
                read_json(args.config),
                args.out,
                repeats=args.repeats,
                base_dir=base,
            )
            if args.compare is not None:
                result = {
                    "report": result,
                    "comparison": compare_reports(result, read_json(args.compare)),
                }
        elif args.command == "suite" and args.suite_command == "record":
            result = record_case(args.suite, args.name, args.run)
        else:
            result = run_suite(args.suite, args.work)
    except (LedgerError, OSError) as exc:
        code = exc.code if isinstance(exc, LedgerError) else "IO_ERROR"
        detail = exc.detail if isinstance(exc, LedgerError) else str(exc)
        print(json.dumps({"error": code, "detail": detail}, ensure_ascii=False), file=sys.stderr)
        return 2

    print(json.dumps(result, ensure_ascii=False, sort_keys=True, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
