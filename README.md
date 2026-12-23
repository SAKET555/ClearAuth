# ClearAuth

A governed prior-authorization assistant: two LLM agents read and write, and plain Python makes every decision.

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

## Evaluation

`eval/` runs three systems on the same 60 synthetic cases: ClearAuth, ClearAuth without the quote checks, and an LLM that
decides alone. It counts wrong approvals, attacks approved and right approvals.

The current version has not been measured yet, so no scores are quoted here. Reports from an earlier version, which
reached the LLM through an agent framework, are kept in [eval/results](eval/results).

## Known limits

- **Wrong approvals are possible.** The earlier version missed its target of zero, mostly on notes that contradict
  themselves. A second LLM agent was tried against this, but it stopped more right approvals than wrong ones, so it was
  removed.
- **False facts can get through.** An attack that states false facts, instead of giving orders, was sometimes approved in
  the earlier version. The system checks what a note says, not whether it is true.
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

## Run one case

Process one synthetic case and print every step:

```
uv run --env-file .env python -m scripts.run_case case-021
```

## Documentation

- [Architecture and design decisions](docs/ARCHITECTURE.md)

## License

Copyright (c) 2026 Saket Hegde. All rights reserved. The code is published for viewing only; see [LICENSE](LICENSE).
