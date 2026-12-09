"""The clean, passing runs that the mutation and robustness evaluations start from."""

from __future__ import annotations

from pathlib import Path

from agentledger.runner import execute_run

from .scenarios import QUESTIONS, Scenario, materialise


def base_runs(work_dir: Path) -> list[Path]:
    """One clean run per topic. Every evaluation case is derived from these."""
    work_dir = Path(work_dir)
    runs: list[Path] = []
    for topic in QUESTIONS:
        scenario = Scenario(name=f"base-{topic}", topic=topic, fault="none")
        config, model = materialise(scenario, work_dir)
        run_dir = work_dir / scenario.name / "run"
        execute_run(config, run_dir, base_dir=work_dir / scenario.name, model=model)
        runs.append(run_dir)
    return runs
