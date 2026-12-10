# ClearAuth

A governed prior-authorization assistant, built on Cognizant's open-source
[Neuro SAN](https://github.com/cognizant-ai-lab/neuro-san) multi-agent framework.

**The LLM reads and writes; code decides.** LLM agents extract facts from a clinical note, with exact quotes. Plain,
tested Python checks those quotes against the payer's policy. Clear-cut cases are approved automatically and everything
else goes to a human. The system never denies a request on its own.

> **Synthetic data only.** The health plan and its policies are fictional. Never use real patient data.

## Status: in progress

| Milestone | State |
|---|---|
| Architecture | Done |
| Policies and startup validation | Done |
| Verifier, injection scanner, criteria engine, decision gate, audit ledger | Done |
| 60 synthetic cases with an independent answer key | Done |
| LLM agents | Next |
| Neuro SAN network, evaluation, API, dashboard, deployment | Planned |

## Run the tests

Requires Python 3.12+ and [uv](https://docs.astral.sh/uv/). No API key needed.

```
uv sync
uv run pytest
```

## Documentation

- [Architecture and design decisions](docs/ARCHITECTURE.md)
- [Learning notes](docs/LEARNING_NOTES.md)
