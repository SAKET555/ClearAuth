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
| LLM agents and Neuro SAN network | Done |
| Evaluation against simpler designs | Next |
| API, dashboard, deployment | Planned |

## Run the tests

Requires Python 3.12+ and [uv](https://docs.astral.sh/uv/). No API key needed.

```
uv sync
uv run pytest
```

## Run the agent network

Copy `.env.example` to `.env` and choose an LLM: Gemini, a local Ollama model, or the built-in pretend LLM (no key).

Process one synthetic case and print every step:

```
uv run --env-file .env python -m scripts.run_case case-021
```

Or start the Neuro SAN server with its visual client:

```
uv run --group studio --env-file .env ns run
```

The case goes into the client's private `sly_data`, not into the chat:
`{"run_id": "demo", "cpt": "72148", "note": "..."}`

## Documentation

- [Architecture and design decisions](docs/ARCHITECTURE.md)
- [Learning notes](docs/LEARNING_NOTES.md)
