# Evaluation

## What we are not claiming

Public agent benchmarks — GAIA, SWE-bench, WebArena, τ-bench, AgentBench — measure a
**model's capability** on tasks chosen by someone else. AgentLedger ships a rule-based
offline model (`deterministic-v1`) that searches, reads one document and returns its
first content line. Run it against any of those benchmarks and it scores zero. That
number would say nothing about the framework, and publishing it would be misleading.

What AgentLedger actually claims is narrower and testable:

1. a recorded run is **reproducible**;
2. a tampered run is **detected**;
3. a changed run is **localised**;
4. a failure is **attributed** to a cause, with evidence.

Each of these is measured below with a recognised method, and none of them depends on a
judgement call.

## Layer 1 — capability and reliability on a task set

`ledger eval` runs a task set and reports the standard metrics.

```bash
ledger eval --tasks examples/tasks.jsonl --config examples/eval-config.json \
  --out /tmp/eval --base examples --repeats 1
```

| Metric | What it means |
|---|---|
| `pass@1` + 95% bootstrap CI | accuracy with an interval, not a bare percentage |
| `pass@k` | unbiased estimator (Chen et al. 2021) that one of k samples is correct |
| `pass^k` | consistency: correct in *every* sample. The reliability number |
| `tokens_per_pass` | cost normalised by success |
| `mcnemar_p` | exact paired test between two reports over the same tasks |

On the bundled 14-task fixture:

```
pass@1   0.643   95% CI [0.357, 0.857]
pass^k   0.643
verdicts     PASS 9, FAIL 5
attribution  NONE 9, RETRIEVAL_MISS 4, MODEL_ERROR 1
tokens_per_pass  643.6
```

Read the interval honestly: with 14 tasks it is wide. That is the point of reporting it.

The fixture deliberately contains failures that a real system would hit — a multi-hop
question, a stopword-dominated query, a term the lexical search cannot match
(`encryption` vs `encrypted`), an unanswerable question, and an answer that is not on the
document's first line. Each failure carries an attribution, which is the workflow the
framework exists to support.

**This fixture is not a quality claim.** It exists to exercise the harness and to show
what a failure looks like once it has been recorded, verified and attributed.

### Plugging in a real model

Add a `provider` block to the eval config and the same command measures a real model:

```json
{ "provider": { "type": "openai", "model": "gpt-4o-mini",
                "base_url": "https://api.openai.com/v1", "api_key_env": "OPENAI_API_KEY" } }
```

With `--repeats 5` and a sampling model, `pass@k` and `pass^k` become meaningful and
`pass^k` is the number worth quoting. Compare two configs with
`--compare other-report.json` to get a paired McNemar p-value rather than two
unrelated percentages.

## Layer 2 — attribution accuracy by mutation testing

The original 24-scenario benchmark is weak evidence: the scenarios were written by the
same people who wrote the attribution rules, so agreement proves little.

`benchmark.mutation_eval` replaces hand-written scenarios with mechanical fault
injection. It takes a clean, passing run, writes one to three faults into it at random
positions, **re-seals the run so that it still verifies**, and asks the engine to name
the cause. The expected label comes from the injection.

```
400 cases    accuracy 1.000    mismatches 0    unverified runs 0
  1 fault    125 / 125
  2 faults   148 / 148
  3 faults   126 / 126
```

Two design choices make this more than a tautology:

- **The precedence order is written twice.** `mutation.PRECEDENCE` restates the rule
  order independently of `attribution.attribute`. For compound faults the expected cause
  is the highest-ranked surviving fault, so the two implementations have to agree — and
  a disagreement shows up as a mismatch.
- **Destroyed faults are not counted.** A `prompt_defect` truncates the tape, which can
  remove a `tool_error` injected alongside it. Each fault has a detector that checks
  whether it is still observable, so the label reflects what is actually in the run.

What this does **not** establish: that the taxonomy matches real-world failures. It
establishes that the rules fire in the documented order, at any position, under
combinations. `SOURCE_DEFECT` is excluded because it is only reachable through human
adjudication.

Building this evaluation found two real defects, both now fixed:

- the oracle counted a `read` call that returned an error as "evidence read";
- a run in which retrieval found nothing was attributed to `MODEL_ERROR`, even though
  the model never received any evidence. It is now `RETRIEVAL_MISS`.

## Layer 3 — objective properties

`benchmark.robustness` measures properties that have a right answer.

| Property | Result |
|---|---|
| Replay fidelity (manifest digest **and** tape bytes) | 3 / 3 |
| Tamper detection, 400 attempts, 8 strategies | 400 / 400 |
| Tamper detection **without** the detached receipt | 390 / 400 |
| Diff localisation (injected step vs reported step) | 15 / 15, all `OUTPUT_CHANGED` |

The tamper strategies are: edit `run.json`, edit `inputs.json`, edit the tape, edit an
artifact, delete a tape line, swap two tape lines, truncate the tape, delete an artifact.

The third row is the interesting one. Without the receipt, ten edits to `run.json` went
undetected — every one of them a change to `verdict`, `attribution`, `usage` or
`outcome`. Nothing inside the run directory commits to those fields; only the detached
receipt does. That is a measured demonstration of why the trust root is stored outside
the run, and it is the reason `verify_run` reports `receipt: false` rather than
pretending the run is fully trusted.

## Reproducing all of it

```bash
python -m benchmark.evaluate      --work /tmp/bench
python -m benchmark.mutation_eval --work /tmp/mutation --cases 400
python -m benchmark.robustness    --work /tmp/robustness --attempts 400
ledger eval --tasks examples/tasks.jsonl --config examples/eval-config.json \
  --out /tmp/eval --base examples
```

All four run offline, without credentials, and are wired into CI.

## Known limitations

- The task fixture is constructed. It is a harness demonstration, not a quality result.
- `pass@k` and `pass^k` are degenerate for a deterministic model: every sample is
  identical, so they equal `pass@1`. They become meaningful with a sampling provider.
- Mutation testing verifies rule precedence and coverage, not taxonomy validity.
- The baseline `search` tool is lexical substring matching over whole files. Several
  fixture failures exist precisely to show that, not to hide it.
- No real-provider run has been executed in this repository. The live path has unit
  tests with an injected transport, not an end-to-end measurement.
