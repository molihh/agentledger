## What and why

<!-- Explain the motivation. The diff shows what changed; say why it needed to. -->

## Checklist

- [ ] `pytest -q` passes
- [ ] `ruff check .` and `ruff format --check .` pass
- [ ] `mypy` passes
- [ ] If attribution changed: `python -m benchmark.evaluate` still passes and new
      causes have scenarios in `benchmark/scenarios.py`
- [ ] No wall-clock value enters `run.json`, `inputs.json` or `tape.jsonl`
- [ ] No new runtime dependency in the core
- [ ] No credential can reach a run directory

## Related issues

```

```
