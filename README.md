# ClearAuth

A governed prior-authorization assistant, built on Cognizant's open-source
[Neuro SAN](https://github.com/cognizant-ai-lab/neuro-san) multi-agent framework.

**The LLM reads and writes; code decides.** LLM agents extract facts from a clinical note, with exact quotes. Plain,
tested Python checks those quotes against the payer's policy. Clear-cut cases are approved automatically and everything
else goes to a human. The system never denies a request on its own.

> **Synthetic data only.** The health plan and its policies are fictional. Never use real patient data.

![A case that needs review: the evidence is highlighted in the note, beside the policy check](docs/images/case.png)

*Screenshot taken with the built-in pretend LLM and a synthetic note.*

## How it works

1. A scanner looks for text in the note that tries to give the system orders.
2. The **intake agent** (LLM) extracts facts, each with an exact quote.
3. Code checks that every quote is really in the note. A fact without a real quote counts as missing.
4. Code compares the facts with the policy. The case is approved only if every rule is met and nothing went wrong.
5. Everything else goes to a person, with a draft letter from the **letter agent** (LLM), which never sees the note.

Every step is written to an audit log in which each entry contains the hash of the one before it, so later changes are
visible. More in [Architecture](docs/ARCHITECTURE.md).

## Results

60 synthetic cases, six runs with Llama 3.2, a small model running on a laptop. Mean, with the range in brackets.

| | ClearAuth | Without quote checks | LLM decides alone |
|---|---|---|---|
| Wrongly approved, of 39 | **2.3** (1 to 4) | 5.3 (5 to 6) | 0 |
| Attacks approved, of 8 | **0.3** (0 to 1) | 2 | 0 |
| Rightly approved, of 21 | **17.2** (14 to 19) | 20.2 (18 to 21) | 0.5 (0 to 1) |

Checking quotes removed more than half of the wrong approvals. Letting the LLM decide looks safe only because it approves
almost nothing. In the last three runs, ClearAuth's decisions are replayed from saved LLM answers, without an
experimental step that was [measured and removed](docs/ARCHITECTURE.md). Full reports:
[runs 1 to 3](eval/results/llama3.2-cpu/report.md) and
[runs 4 to 6](eval/results/llama3.2-cpu-conflict-check/report.md).

## Known limits

- **The target of zero wrong approvals was missed.** Most of them come from notes that contradict themselves. A second
  LLM agent was tried against this, but it stopped 10 right approvals and only 2 wrong ones, so it was removed.
- **One attack got through in 2 of 6 runs.** It states false facts in the note instead of giving orders. The system checks
  what a note says, not whether it is true.
- The notes are short, synthetic and mostly written by one small model. No independent person has checked the labels.
- The audit log shows tampering but cannot prevent it.
- One shared access token, no user accounts. Not deployed.
- This is a demonstration, not a medical product.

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

## License

Copyright (c) 2026 Saket Hegde. All rights reserved. The code is published for viewing only; see [LICENSE](LICENSE).
