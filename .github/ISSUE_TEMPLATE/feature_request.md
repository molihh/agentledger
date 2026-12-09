---
name: Feature request
about: Suggest a capability or a change in behaviour
title: ""
labels: enhancement
---

## Problem

<!-- What is hard or impossible today? Describe the situation, not the solution. -->

## Proposal

<!-- What you would like to exist. -->

## Design considerations

AgentLedger has a few load-bearing constraints. Please say how the proposal respects them:

- [ ] The core stays dependency-free
- [ ] Nothing wall-clock derived enters `run.json`, `inputs.json` or `tape.jsonl`
- [ ] Refusals are named in `errors.py` and recorded on the tape, never silently skipped
- [ ] Attribution rules cite tape entries as evidence, or return `UNKNOWN`
- [ ] Credentials never reach a run directory

## Alternatives considered

```

```
