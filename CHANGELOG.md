# Changelog

All notable changes to this project are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and this
project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.1.0] - 2026-12-09

### Added

- Run recording: frozen inputs, hash-chained tape of model calls, tool calls and control
  events, content-addressed artifacts, manifest and detached receipt.
- `ledger verify`: recomputes every commitment and refuses a tampered, truncated or
  reordered run.
- `ledger replay`: tape-driven re-execution that needs no workspace, credentials or
  network, and fails loudly if the agent's requests diverge from the record.
- `ledger diff`: first-divergence diff classified as step, input or output change.
- Oracle and verdict: `PASS` / `FAIL` / `NOT_MEASURED`, with an unmeasured run never
  reported as a pass.
- Failure attribution across eight causes, each citing tape entries as evidence.
- Human adjudication journal, append-only and hash-chained, that never mutates a run.
- Policy gates and hard budget caps; refusals are recorded rather than skipped.
- Golden-run regression suites.
- MCP client over stdio JSON-RPC, with replay independent of the server.
- OpenAI-compatible live provider adapter with an injectable transport; credentials are
  read from the environment only.
- Attribution benchmark: 24 constructed scenarios over 8 causes, with last-step,
  majority and seeded-random baselines.
- `ledger eval`: task-set evaluation reporting `pass@1` with a 95% bootstrap interval,
  the unbiased `pass@k`, `pass^k` consistency, cost normalised by success, and a paired
  McNemar comparison between two reports.
- `agentledger.stats`: the estimators behind those numbers — `pass_at_k`, `pass_pow_k`,
  `bootstrap_ci`, `mcnemar_exact`, `compare_paired`.
- `agentledger.mutation` and `benchmark.mutation_eval`: fault injection into a recorded
  run, re-sealed so it still verifies, giving attribution a mechanical ground truth.
  400/400 on single and compound faults.
- `benchmark.robustness`: replay fidelity, tamper detection with and without the
  detached receipt, and diff localisation accuracy.

### Fixed

- The oracle counted a `read` call that returned an error as "evidence read".
- A run in which retrieval found nothing was attributed to `MODEL_ERROR` even though the
  model never received evidence; it is now `RETRIEVAL_MISS`.

[0.1.0]: https://github.com/your-org/agentledger/releases/tag/v0.1.0
