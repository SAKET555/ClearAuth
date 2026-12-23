# ClearAuth

A decision engine for requests that must follow written rules. **The LLM reads and writes; code decides.**

Many companies have people who compare a written request with a policy: an insurer approving a scan, an IT team granting
database access. An LLM reads such text well, but it can invent facts, be manipulated, and answer differently each time.
So ClearAuth lets the LLM find the facts, makes it prove each one with an exact quote, and leaves the decision to plain,
tested Python.

> **Synthetic data only.** The organisations and policies are fictional. Never use real personal data.

![An IT access request that needs review: verified evidence is highlighted beside the policy check](docs/images/case.png)

*Screenshot taken with the built-in pretend LLM and a synthetic request.*

## How it works

1. A **scanner** looks for text that tries to give the system orders.
2. The **intake agent** (LLM) extracts facts, each with an exact quote.
3. The **verifier** checks that every quote is really in the request. No real quote, no fact.
4. The **rules** compare the facts with the policy.
5. The **gate** approves only if every rule is met and nothing went wrong. Everything else goes to a person, with a draft
   letter from the **letter agent** (LLM), which never sees the request.

Three promises are built into the code:

- **It never denies.** The machine can say "approve" or "ask a person". It has no word for "deny".
- **It fails closed.** A timeout, a bad answer or a crash sends the case to a person.
- **It leaves a trail.** Every step goes into an audit log where each entry contains the hash of the one before it.

## One engine, many domains

A domain is a folder of files, not code:

```
data/policies/it-access/
  domain.json              the words this field uses, such as "access request"
  production-db-read.md    the policy for people
  production-db-read.json  the same policy for the machine
```

Two domains are included: **health** (prior authorization, 3 policies) and **IT** (production database access, 1 policy).
The server refuses to start if the two versions of a policy disagree about a limit. A new kind of rule needs a few lines
of Python; a new policy that uses the existing kinds needs none.

## What if a rule were different?

![Changing a 30-day limit to 14 days shows which past approvals would change](docs/images/what-if.png)

Before changing a limit, try it on past cases. ClearAuth shows which decisions would change, and warns if the new limit
would approve something a person denied. This needs no LLM: the facts were verified when each case arrived, so the same
rules can simply run again. It is instant, repeatable and changes nothing that is stored.

## Known limits

- **It checks what a request says, not whether it is true.** "My manager approved this" is a claim. A real installation
  should confirm it with another system.
- **Wrong approvals are possible**, mostly when a request contradicts itself.
- The checks for negation and "not done yet" are English word lists. They catch common wording, not all wording.
- The IT domain is tested with a pretend LLM, but its accuracy with a real one has not been measured.
- The audit log shows tampering but cannot prevent it.
- One shared access token, no user accounts. Not deployed.

## Evaluation

`eval/` compares three systems on 60 synthetic health cases: ClearAuth, ClearAuth without the quote checks, and an LLM that
decides alone. The current version has not been measured yet, so no scores are quoted here. Reports from an earlier version
are kept in [eval/results](eval/results).

## Run it

Requires Python 3.12+, [uv](https://docs.astral.sh/uv/) and, for the dashboard, [Node.js](https://nodejs.org/).

```
uv sync
uv run pytest
```

The tests need no API key. For the dashboard, copy `.env.example` to `.env` and choose an LLM: Gemini, a local Ollama
model, or the built-in pretend one (no key).

```
cd frontend && npm ci && npm run build && cd ..
uv run --env-file .env python -m scripts.load_demo
uv run --env-file .env uvicorn backend.app:app
```

`load_demo` is optional. It adds synthetic past cases, so the what-if page has something to show. Then open
http://localhost:8000.

## More

- [Architecture and design decisions](docs/ARCHITECTURE.md)

## License

Copyright (c) 2026 Saket Hegde. All rights reserved. The code is published for viewing only; see [LICENSE](LICENSE).
