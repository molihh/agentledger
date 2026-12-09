# Contributing

Thanks for considering a contribution.

## Setup

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
```

## Before opening a pull request

```bash
pytest -q
ruff check .
ruff format --check .
mypy
python -m benchmark.evaluate --work /tmp/bench
```

## What we care about

- **The core stays dependency-free.** Providers and MCP are adapters. If a change needs a
  runtime dependency, argue for it in an issue first.
- **Refusals are named and recorded.** New failure modes get a code in `errors.py` and
  leave a trace on the tape. Nothing is silently skipped.
- **Determinism is not negotiable.** Nothing wall-clock derived may enter `run.json`,
  `inputs.json` or `tape.jsonl`. Timestamps belong in the adjudication journal, which
  sits outside the run.
- **Attribution rules cite evidence.** A rule that cannot point at tape entries should
  return `UNKNOWN`.
- **Secrets never reach a run.** Credentials come from the environment. There is a test
  asserting this; do not weaken it.

## Adding a cause to the taxonomy

Extend `attribution.CAUSES`, add the rule with its evidence, and add scenarios to
`benchmark/scenarios.py` so the benchmark covers the new cause. A cause with no scenario
is a cause nobody can verify.

## Commit messages

Explain why, not what. The diff already says what changed.
