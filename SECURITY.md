# Security

## Reporting a vulnerability

Please do not open a public issue for a security problem. Use GitHub's private
vulnerability reporting on this repository, or contact the maintainers directly.

We aim to acknowledge a report within 72 hours.

## Threat model

AgentLedger is a local recording and verification tool. Its guarantees:

- **Tamper evidence, not tamper prevention.** The hash chain and detached receipt make
  modification, deletion and reordering of a recorded run detectable. They do not stop
  someone with write access from deleting the whole run directory and its receipt
  together. Store receipts somewhere the run's writer cannot reach if you need the
  stronger property.
- **The receipt is load-bearing, and this is measured.** Nothing inside the run directory
  commits to `verdict`, `attribution`, `usage` or `outcome` in `run.json`; only the
  receipt does. `benchmark.robustness` detects 400/400 tamper attempts with the receipt
  present and 390/400 without it — the ten misses are exactly edits to those fields. If
  you run `ledger verify` on a directory with no receipt, it reports `receipt: false` and
  you are only getting internal consistency, not a trust check.
- **No credential storage.** Provider credentials are read from environment variables at
  call time. They are never written to a config, `inputs.json`, the tape or an artifact.
- **Path containment.** The built-in `read` tool refuses paths that resolve outside the
  workspace. Custom tools are responsible for their own containment.
- **MCP servers are trusted.** A configured MCP server runs as a child process with your
  user's permissions. Only configure servers you trust.

## Known limitations

- The bundled `search` tool loads whole files into memory and is intended for small local
  corpora.
- There is no authentication or authorisation layer; AgentLedger is a library and CLI,
  not a service.
