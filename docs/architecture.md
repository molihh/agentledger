# Architecture

## Data flow

```
config.json ──► execute_run
                   │
                   ├─ freeze inputs ──────────────► inputs.json
                   │    agent spec, task, tool schemas,
                   │    corpus digest, oracle, policy, budget
                   │
                   ├─ Agent loop ─────────────────► tape.jsonl
                   │    model_call / tool_call / control
                   │    each entry hash-chained
                   │
                   ├─ artifacts ──────────────────► artifacts/<sha256>
                   │
                   └─ assemble_run
                        ├─ verdict      (oracle vs outcome vs tape)
                        ├─ attribution  (taxonomy, citing tape entries)
                        ├─ run.json     (manifest: all commitments)
                        └─ <run>.receipt.json (detached trust root)
```

`replay_run` reads `inputs.json` and `tape.jsonl`, rebuilds the agent with replay
adapters, and writes a second run directory. It never touches the workspace, a provider
or an MCP server.

## Modules

| Module | Responsibility |
|---|---|
| `canonical.py` | Canonical JSON and SHA-256. Every digest in the system goes through here. |
| `errors.py` | Stable error codes. Refusals are named, not prose. |
| `store.py` | Content-addressed blob store. |
| `tape.py` | The hash-chained record: `TapeEntry`, `TapeWriter`, `TapeReader.verify`. |
| `manifest.py` | `RunManifest`, run-directory IO, detached receipt. |
| `verify.py` | Recomputes every commitment and raises at the first inconsistency. |
| `agent.py` | The agent loop, policy gates and budget charges. |
| `tools.py` | Tool protocol, registry, and the built-in `search` / `read`. |
| `models.py` | Model protocol and the offline `deterministic-v1` model. |
| `providers.py` | OpenAI-compatible live adapter with an injectable transport. |
| `mcp.py` | stdio JSON-RPC MCP client and the `MCPTool` adapter. |
| `oracle.py` | Frozen ground truth and the verdict. |
| `attribution.py` | Failure taxonomy and evidence-based attribution. |
| `adjudication.py` | Append-only human decision journal. |
| `gates.py` | Policy: which tools and models may run. |
| `budget.py` | Hard caps with a usage ledger. |
| `runner.py` | `execute_run` and `assemble_run`. |
| `replay.py` | `TapePlayer` and `replay_run`. |
| `diff.py` | First-divergence diff with classification. |
| `suite.py` | Golden-run regression suites. |
| `cli.py` | The `ledger` command. |

## Why the tape is a hash chain

Each entry stores `prev`, the digest of the entry before it, and `entry_digest`, the
digest of its own body. Editing an entry changes its digest; removing or reordering an
entry breaks the `prev` link or the sequence number. `verify` therefore detects
modification, deletion and reordering, not just corruption.

The manifest adds a second layer: it commits to `tape_head` and `tape_length`, so a
truncated tape cannot be presented as complete. The detached receipt commits to the
manifest digest and lives outside the run directory, so an attacker who rewrites the run
cannot also rewrite the receipt without detection.

## Why replay is deterministic

Replaying a nondeterministic system by running it again cannot be deterministic. Replay
therefore does not call the model or the tools: it re-drives the same loop and injects
the recorded output for each step, refusing any request whose digest differs from the
recorded one. Consequences:

- a changed agent produces a different request and replay fails loudly instead of
  silently producing a different answer;
- replay needs no credentials, no network and no workspace;
- a regression suite can run in CI on any platform.

## Attribution precedence

Rules are evaluated in order, and each returns tape entries as evidence:

1. verdict `PASS` → `NONE`
2. verdict `NOT_MEASURED` → `UNKNOWN` (no oracle, so nothing can be claimed)
3. budget control event → `BUDGET_EXCEEDED`
4. gate control event → `GATE_REFUSED`
5. tool call returned an error → `TOOL_ERROR`
6. run hit the step limit → `PROMPT_DEFECT`
7. required evidence never read → `RETRIEVAL_MISS`
8. retrieval ran but no document was read successfully → `RETRIEVAL_MISS`
9. evidence read but answer wrong → `MODEL_ERROR`
10. otherwise → `UNKNOWN`, for human adjudication

Step 6 precedes step 7 deliberately: when a run is truncated, unread evidence is a
consequence of the truncation and proves nothing about retrieval. Step 8 requires that a
search was actually attempted; a run with no retrieval at all falls through to `UNKNOWN`
rather than blaming retrieval for something it was never asked to do.

`SOURCE_DEFECT` is never produced by the machine. A wrong oracle is a human judgement,
so it is reached only through `ledger adjudicate --decision OVERRIDE --cause SOURCE_DEFECT`.
