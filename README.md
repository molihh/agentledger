# AgentLedger

**Deterministic, replayable, diffable and auditable runs for AI agents.**
**让每一次 AI agent 运行都可回放、可 diff、可归因、可审计。**

---

## The problem / 问题

An agent run is not reproducible. Change a prompt and you cannot tell whether it got
better or worse. A production incident cannot be replayed. When a task fails, nobody knows
whether to blame retrieval, a tool, the model or the prompt.

AgentLedger records every model call, tool call and control decision into a hash-chained
tape, freezes the inputs, and seals the run with a detached receipt. From that record you
can replay the run byte-for-byte without the workspace, the network or an API key, diff
two runs down to the first divergent step, and attribute a failure to a specific layer.

agent 运行不可复现。改了 prompt 不知道变好还是变坏；线上问题无法重放；任务失败了不知道该怪
检索、工具、模型还是 prompt。AgentLedger 把每次模型调用、工具调用和控制决策写进哈希链
tape，冻结输入，用分离式 receipt 封存运行记录——之后无需工作区、无需网络、无需 API key
就能字节级重放，diff 到第一个分叉点，并把失败归因到具体层。

## Quickstart / 30 秒上手

```bash
pip install -e ".[dev]"

ledger run    --config examples/config.json --out runs/demo
ledger verify --run runs/demo
ledger replay --run runs/demo --out runs/demo-replay
ledger diff   runs/demo runs/demo-replay
```

No API key, no network, no external services. The bundled `deterministic-v1` model is a
rule-based offline model so the whole loop runs anywhere.

## What it gives you / 核心能力

| Capability | What it means |
|---|---|
| **Replay without the world** | Re-execute a run from its tape. No workspace, no credentials, no network — which is what makes agent regression tests possible in CI. |
| **First-divergence diff** | Not "these runs differ" but "step 0, model call, the input changed". |
| **Tamper-evident audit chain** | Every tape entry commits to its content and to the previous entry. Edit one line and `verify` refuses. |
| **Failure attribution** | A failed task is attributed to retrieval, tool, model, prompt, budget, gate or an unmeasured oracle — always citing tape entries as evidence. |
| **Human adjudication** | A machine attribution can be accepted or overridden. The decision is appended to a hash-chained journal and never mutates the recorded run. |
| **Gates and budgets** | Policy refuses unauthorised tools and models; budget caps are hard. Refusals are recorded, not silently skipped. |
| **Golden-run suites** | Pin runs by manifest digest and replay them as regression tests. |

## Evidence / 证据

Three independent layers, all reproducible offline. Full method, numbers and
limitations: [docs/evaluation.md](docs/evaluation.md).

**1. Task-set reliability** — `ledger eval` reports `pass@1` with a 95% bootstrap
interval, the unbiased `pass@k`, `pass^k` consistency, cost per pass, and a paired
McNemar test between two reports. On the bundled 14-task fixture: `pass@1 = 0.643`,
CI `[0.357, 0.857]`, 9 pass / 4 `RETRIEVAL_MISS` / 1 `MODEL_ERROR`. The fixture contains
deliberate failures — multi-hop, stopword-dominated, morphologically mismatched,
unanswerable — so the interval is wide and the failure attribution is the point.

**2. Attribution by mutation testing** — 400 cases built by injecting one to three
faults at random positions into a clean run, re-sealing it so it still verifies, and
asking the engine to name the cause. **400/400**, including 274 compound cases. The
precedence order is written twice, independently, so the two must agree. Building this
found two real defects, both fixed.

**3. Objective properties** — replay fidelity 3/3 (manifest digest *and* tape bytes);
tamper detection 400/400 across 8 strategies; diff localisation 15/15. Without the
detached receipt, tamper detection drops to 390/400 — the ten misses are all edits to
`verdict` / `attribution` / `usage` in `run.json`, which nothing inside the run commits
to. That is a measured demonstration of why the trust root lives outside the run.

## Attribution benchmark / 归因基准

`python -m benchmark.evaluate --work /tmp/bench` builds 24 scenarios across 8 root causes,
each constructed so the ground truth is known by construction, then asks the attribution
engine to recover the cause from the recorded tape alone.

| Predictor | Accuracy |
|---|---|
| **AgentLedger attribution** | **100%** |
| Last-tape-step heuristic | 25% |
| Random (seeded) | 21% |
| Majority class | 12.5% |

**Read this honestly:** these are constructed scenarios with known ground truth, not a
sample of real production failures. The number demonstrates that the taxonomy is
recoverable from evidence and that naive heuristics are not — it is not a claim about
real-world agent reliability. `SOURCE_DEFECT` is deliberately excluded because it is only
reachable through human adjudication. The mutation evaluation above is the stronger
evidence; this benchmark is kept because the baselines are easy to reason about.

## Concepts / 概念

```
run/
├── inputs.json          frozen inputs: agent spec, task, tool schemas, policy, budget, corpus digest
├── tape.jsonl           append-only hash chain of model calls, tool calls and control events
├── artifacts/           content-addressed blobs
├── run.json             manifest: commitments to all of the above, plus outcome, verdict, attribution
└── <run>.receipt.json   detached trust root, written next to the run, never inside it
```

- **Run** — one immutable directory. Nothing in it is wall-clock derived, so the same
  inputs produce byte-identical manifests.
- **Tape** — the ordered record. Each entry commits to its own content and to the digest
  of the entry before it.
- **Oracle** — frozen ground truth per task. Without one a run is recorded and replayable
  but its verdict is `NOT_MEASURED`; AgentLedger never turns an unmeasured run into a pass.
- **Verdict** — `PASS` / `FAIL` / `NOT_MEASURED`.
- **Attribution** — the layer responsible for a failure, with tape entries as evidence.
- **Adjudication** — a human decision about an attribution, appended to a journal beside
  the run.

See [docs/architecture.md](docs/architecture.md) for the module map and data flow,
[docs/extending.md](docs/extending.md) for adding tools, models and MCP servers, and
[docs/evaluation.md](docs/evaluation.md) for how the claims are measured.

## CLI

```
ledger run         --config <file> --out <dir>          execute and record a run
ledger verify      --run <dir> [--receipt <file>]       recompute every commitment
ledger replay      --run <dir> --out <dir>              re-execute from the tape
ledger diff        <left> <right>                       first divergence, classified
ledger inspect     --run <dir>                          manifest and tape summary
ledger attribution --run <dir>                          machine and human attribution
ledger adjudicate  --run <dir> --task <id> ...          record a human decision
ledger suite record --suite <dir> --name <n> --run <d>  pin a golden run
ledger suite run    --suite <dir> --work <dir>          replay every golden run
ledger eval        --tasks <jsonl> --config <file> --out <dir>
                    [--base <dir>] [--repeats N] [--compare <report.json>]
                    evaluate a task set: pass@1 + CI, pass@k, pass^k, cost, McNemar
```

## Design decisions / 设计取舍

- **Zero runtime dependencies.** The core is stdlib only. Providers and MCP are adapters,
  not requirements.
- **Replay is not re-running the model.** It re-drives the loop with recorded outputs and
  refuses any request that is not the recorded one. That is the only way to be
  deterministic; it is also why a changed agent is detected rather than hidden.
- **Refusals are recorded.** A gated tool call, an exhausted budget and a tool error all
  appear on the tape. Nothing is silently skipped.
- **An unmeasured run is not a pass.** No oracle means `NOT_MEASURED`, and attribution
  says so instead of guessing.

## Roadmap

- Live provider adapters beyond the OpenAI-compatible shape.
- Streaming tool results and parallel tool calls.
- A public benchmark built from real, consented agent trajectories.

## License

Apache-2.0. See [LICENSE](LICENSE).
