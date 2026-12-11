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
| API, audit trail and reviewer dashboard | Done |
| Evaluation against simpler designs | Done, see [results](eval/results/llama3.2-cpu/report.md) |
| Deployment | Planned |

## Run the tests

Requires Python 3.12+ and [uv](https://docs.astral.sh/uv/). No API key needed.

```
uv sync
uv run pytest
```

## Run the dashboard

Requires [Node.js](https://nodejs.org/) to build the pages once. Copy `.env.example` to `.env` and choose an LLM: Gemini,
a local Ollama model, or the built-in pretend LLM (no key).

```
cd frontend && npm ci && npm run build && cd ..
uv run --env-file .env uvicorn backend.app:app
```

Open http://localhost:8000 and load one of the example notes.

## Run the agent network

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
