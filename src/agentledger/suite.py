"""Golden-run regression suites.

A suite pins recorded runs by manifest digest. Running the suite replays each one from
its tape and fails if the bytes move, which is how a change to agent code, prompts or
tools is caught before it ships.
"""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

from .errors import RUN_EXISTS, LedgerError
from .manifest import load_manifest, read_json, write_json
from .replay import replay_run

SUITE_SCHEMA = "agentledger/suite/1"


def suite_file(suite_dir: Path) -> Path:
    return Path(suite_dir) / "suite.json"


def read_cases(suite_dir: Path) -> list[dict[str, Any]]:
    path = suite_file(suite_dir)
    if not path.is_file():
        return []
    return list(read_json(path).get("cases", []))


def record_case(suite_dir: Path, name: str, run_dir: Path) -> dict[str, Any]:
    suite_dir = Path(suite_dir)
    golden = suite_dir / "golden" / name
    if golden.exists():
        raise LedgerError(RUN_EXISTS, str(golden))
    golden.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(Path(run_dir), golden)

    manifest = load_manifest(golden)
    cases = read_cases(suite_dir)
    if any(case["name"] == name for case in cases):
        raise LedgerError(RUN_EXISTS, f"suite case {name}")
    cases.append(
        {"name": name, "run": f"golden/{name}", "manifest_digest": manifest.manifest_digest()}
    )
    write_json(suite_file(suite_dir), {"schema": SUITE_SCHEMA, "cases": cases})
    return cases[-1]


def run_suite(suite_dir: Path, work_dir: Path) -> dict[str, Any]:
    suite_dir = Path(suite_dir)
    work_dir = Path(work_dir)
    results: list[dict[str, Any]] = []
    for case in read_cases(suite_dir):
        golden = suite_dir / case["run"]
        target = work_dir / case["name"]
        if target.exists():
            shutil.rmtree(target)
        report = replay_run(golden, target)
        passed = (
            report["status"] == "IDENTICAL"
            and report["original_manifest_digest"] == case["manifest_digest"]
        )
        results.append(
            {
                "name": case["name"],
                "status": "PASS" if passed else "FAIL",
                "expected_manifest_digest": case["manifest_digest"],
                "actual_manifest_digest": report["replay_manifest_digest"],
                "verdict": load_manifest(golden).verdict["status"],
                "attribution": load_manifest(golden).attribution["cause"],
            }
        )
    return {
        "status": "PASS" if all(item["status"] == "PASS" for item in results) else "FAIL",
        "cases": results,
    }
