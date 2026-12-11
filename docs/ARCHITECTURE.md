# ClearAuth: Architecture

Status: **approved.** Hosting is Google Cloud Run with Gemini, as in the original brief. AWS was considered in detail and
rejected on cost (section 11).

> Synthetic data only. "ClearAuth Demo Health Plan" and its policies are fictional.

Contents:
[1. Big idea](#1-the-big-idea) ·
[2. Data flow](#2-data-flow) ·
[3. Components](#3-components-and-responsibilities) ·
[4. Data models](#4-data-models) ·
[5. Neuro SAN facts](#5-what-we-verified-about-neuro-san) ·
[6. Decisions](#6-key-decisions-and-rejected-alternatives) ·
[7. Failure handling](#7-fail-closed-table) ·
[8. Threats](#8-threat-model) ·
[9. Evaluation](#9-evaluation-design) ·
[10. Layout](#10-repository-layout) ·
[11. Deployment](#11-deployment) ·
[12. Agreed additions](#12-agreed-additions) ·
[13. Prerequisites](#13-prerequisites-by-milestone)

---

## 1. The big idea

**The LLM reads and writes; code decides.**

A doctor's note is messy human language, which LLMs read well. Whether "6 weeks" satisfies "at least 6 weeks" is
arithmetic, which code does perfectly and identically every time. ClearAuth puts each job where it belongs:

| Step | Who does it | Why |
|---|---|---|
| Find facts in the note, with exact quotes | LLM (intake agent) | Language understanding |
| Check the quotes are real, check criteria, decide | Python | Must be repeatable, testable, explainable |
| Look for a sentence that contradicts the evidence, before an approval | LLM (conflict agent) | Language understanding. It can only stop an approval |
| Write a letter asking for missing information | LLM (letter agent) | Language generation, no authority |
| Deny a request | Human only | High-stakes, needs accountability |

The machine has two possible outcomes: `APPROVE` or `PEND` (send to a human). It has no way to say "deny".

## 2. Data flow

```mermaid
flowchart TD
    Doctor["Submitter<br/>CPT code + clinical note"] --> API["FastAPI backend"]
    API -->|"CASE_RECEIVED"| DB[("Database<br/>cases + ledger")]
    API -->|"message: 'Process the case'<br/>sly_data: note, CPT, run_id"| FM

    subgraph NS["Neuro SAN network (in-process)"]
        FM["front_man (LLM)<br/>never sees the note"] -->|"calls one tool"| PT["process_case (coded tool)<br/>thin adapter"]
        PT --> PIPE
        subgraph PIPE["core/pipeline.py: fixed order, plain Python"]
            P1["1. Policy lookup"] --> P2["2. Injection scan"]
            P2 --> P3["3. Request facts"]
            P3 --> P4["4. Verify evidence"]
            P4 --> P5["5. Check criteria"]
            P5 --> P6{"6. Decision gate"}
            P6 -->|"about to approve"| P8["Conflict check,<br/>then decide again"]
            P6 -->|"PEND with missing info"| P7["7. Request letter"]
        end
        P3 <-->|"use_tool()"| IA["intake_agent (LLM)"]
        P8 <-->|"use_tool()"| CA["conflict_agent (LLM)"]
        P7 <-->|"use_tool()"| LA["letter_agent (LLM)<br/>never sees the note"]
    end

    PIPE -->|"sly_data: result + audit events"| API
    API -->|"one transaction:<br/>status + ledger entries"| DB
    DB --> UI["React reviewer dashboard"]
    UI -->|"human approve / deny"| API
```

How to read it:

1. The backend stores the case and logs `CASE_RECEIVED` **before** any LLM runs, so a crash can never make a case vanish.
2. The note goes into `sly_data`, Neuro SAN's private channel. The front-man only sees "Process the case."
3. The front-man calls one tool. From then on, **Python controls the order of every step**.
4. Python calls the LLM agents when it needs language work, and treats their replies as untrusted text.
5. The result returns through `sly_data`, never through a chat reply.
6. The backend saves the status and the audit entries in **one database transaction**: no decision without its audit trail.

## 3. Components and responsibilities

### `core/`: pure logic, no LLM, network or database imports

| Module | Job | Does **not** do |
|---|---|---|
| `models.py` | Typed data shapes (Pydantic) | Logic |
| `policies.py` | Load and validate policies; exact lookup by CPT code | Search or guess |
| `scanner.py` | Match prompt-injection patterns and report which matched | Decide |
| `verifier.py` | Keep only facts whose quote is really in the note | Interpret policy |
| `conflicts.py` | Prepare the conflict check and read its answer | Decide |
| `criteria.py` | Return `met / not_met / missing` for each criterion | Decide the case |
| `gate.py` | Turn criteria + scan + errors into `APPROVE` or `PEND` | Deny |
| `ledger.py` | Canonical JSON, SHA-256 chaining, `verify_chain()` | Store anything |
| `pipeline.py` | Run the steps in fixed order; catch all failures | Know what Neuro SAN is |

`pipeline.py` receives an `AgentCaller`, a single function: `(agent_name, args) -> str`.
In production this is Neuro SAN. In tests it is a fake. That is why the whole safety path can be tested with no API key.

### The rest

| Part | Job |
|---|---|
| `registries/clearauth.hocon` | Declares the front-man, the three LLM agents and the coded tool |
| `coded_tools/clearauth/process_case.py` | Thin adapter: reads `sly_data`, runs the pipeline, writes the result back |
| `backend/` | API, database, ledger storage, human review, Neuro SAN session adapter |
| `frontend/` | Queue, case and audit pages |
| `scripts/make_cases.py` | Synthetic cases with an answer key |
| `eval/` | Ablation study |

## 4. Data models

Shown in simplified form.

**Policy** (`data/policies/72148.json`, illustrative)

```json
{
  "cpt": "72148",
  "version": "1.0",
  "title": "MRI lumbar spine without contrast",
  "fields": {
    "symptom_duration_weeks": { "type": "number", "description": "How long symptoms have lasted, in weeks" },
    "conservative_therapy_completed": { "type": "boolean", "description": "..." },
    "cauda_equina_symptoms": { "type": "boolean", "description": "..." }
  },
  "criteria": [
    {
      "id": "duration",
      "type": "min_duration_weeks",
      "field": "symptom_duration_weeks",
      "min_weeks": 6,
      "section": "2.1",
      "bypass_if_any": { "fields": ["cauda_equina_symptoms"], "section": "3.1" }
    }
  ]
}
```

- `fields` drives the intake prompt, so adding a policy needs no prompt or code change.
- `bypass_if_any` belongs to **one criterion**, not the whole policy. A red flag skips the waiting period and nothing else.

**Facts: from claim to evidence**

```text
ExtractedFact  { value, quote, conflicting_quote|null }   what the LLM claimed
VerifiedFact   { value, quote, status, note_span }        what code accepted
               status: verified | quote_not_found | inconsistent | conflicting | absent
```

Only `verified` counts as evidence. Every other status means the fact is treated as missing.

`note_span` (start and end position) lets the dashboard highlight the evidence.

**Criteria and decision**

```text
CriterionResult { criterion_id, outcome: met|not_met|missing, quote, section, reason }

Decision     = APPROVE | PEND        used by the machine; has no DENY member
ReviewAction = APPROVE | DENY        used by humans; DENY requires a reason

PipelineResult { run_id, decision, reasons[], criteria[], facts[], scan, letter|null, events[] }
```

`Decision` and `ReviewAction` are **separate types**. "Never auto-deny" is therefore not just a rule we follow: the
machine's vocabulary has no word for it.

**Case status**

```mermaid
stateDiagram-v2
    [*] --> PROCESSING
    PROCESSING --> AUTO_APPROVED: gate says APPROVE
    PROCESSING --> PENDING_REVIEW: gate says PEND, or anything failed
    PENDING_REVIEW --> HUMAN_APPROVED: reviewer approves
    PENDING_REVIEW --> HUMAN_DENIED: reviewer denies with a reason
```

**Ledger entry**

```text
{ seq, case_id, event_type, timestamp, actor, payload, prev_hash, hash }
hash = SHA-256( canonical JSON of every other field )
```

Canonical JSON means sorted keys, fixed separators, UTF-8 and no NaN, so the same data always gives the same bytes. The
`DECISION` payload also records the policy version, the policy file hash and the model name. That lets us answer, "Which
rules were in force when this was approved?"

## 5. What we verified about Neuro SAN

Read from the installed source of `neuro-san 0.7.27` (the version pinned by `neuro-san-studio 0.4.5`). Rows marked
**ran** were also confirmed with a throwaway script using a fake LLM.

| Finding | Evidence | Effect on our design |
|---|---|---|
| The front-man cannot be a coded tool | `agent_network.py`, `find_front_man()` | Front-man must be an LLM, so we give it no information and no power |
| A coded tool can call LLM agents with `args["activation_capsule"].use_tool(name, args, sly_data)` | `activation_capsule.py`, **ran** | Python can control the order of steps |
| `sly_data` is hidden from the client unless listed in `allow.to_upstream.sly_data` | `sly_data_redactor.py`, **ran** | We expose one key: the result |
| Exceptions in tools and LLMs become ordinary `"Error: ..."` **text**; they are not raised | `attempt_invoke()`, **ran** | We can never treat "got a reply" as "it worked" |
| Agent timeouts also return text | `max_execution_seconds`, **ran** | Same |
| If the front-man skips the tool, its reply can say "APPROVED!" | **ran** | Reply text is ignored; no valid result means `PEND` |
| A value already in the request's `sly_data` is returned unchanged if the tool is skipped | **ran** | The result must carry this run's `run_id` |
| The front-man can call the tool twice in one turn | **ran** | The tool claims the run first and ignores repeats |
| `{` and `}` in string arguments become `{{` and `}}` | `argument_assigner.py`, **ran** | A quote containing braces fails verification and goes to `PEND` (safe) |
| A tool must declare at least one parameter | **ran** | `process_case` takes a dummy `request` parameter |
| `neuro-san-studio` installs its own top-level `coded_tools` package, which hides ours | **ran** | `coded_tools/__init__.py` is required |
| Each direct session reloads the model catalogue: about 2.5 s on this laptop; 8 in parallel took up to 19.6 s | **ran** | Load once and share it (decision D9) |
| `Timeout(name, seconds)` never fires. Only `set_limit_in_seconds()` starts the clock | `timeout.py`, **ran** | The adapter calls it, and a test checks that a stuck run ends |
| Environment variables in HOCON always arrive as text | **ran** | Timeouts in the network file are fixed numbers |
| A custom LangChain chat model can be set with `llm_config.class` | HOCON reference, **ran** | This is how mock-LLM mode plugs in |


Not yet verified, to be checked in the milestone that needs it: entering `sly_data` in the nsflow UI (M5), a real Gemini
call and its extraction quality (M4), Ollama tool-calling with the local models (M4).

## 6. Key decisions and rejected alternatives

### D1. One coded tool runs the whole pipeline

The front-man has exactly one tool, `process_case`. Inside it, Python runs every step.

| Rejected | Why |
|---|---|
| One tool per step, with the front-man calling them in order | An LLM would control the safety path. It could skip the scanner or reorder steps |
| Remove the front-man's LLM with middleware that fakes its replies | Fully deterministic and saves two small LLM calls, but works against the framework. Worth revisiting if the evaluation shows the front-man skipping its tool |
| No agent framework, just Python calling an LLM | Simplest, but loses swappable models, per-agent limits, tracing and the visual debugger |

**Trade-off:** the front-man is a real LLM, so it may occasionally fail to call the tool. That costs automation, never
safety: no result means `PEND`. The evaluation will count how often it happens.

### D2. The decision travels in `sly_data`, and is checked on arrival

The backend accepts a result only if it parses as a `PipelineResult` **and** has the matching `run_id`. Otherwise: `PEND`.

*Rejected:* parsing the chat reply. In our test, a front-man that skipped its tool replied "APPROVED! no tool needed".

### D3. Exact policy lookup by CPT code, not vector search

A CPT code is an exact key. A dictionary lookup returns the right policy or nothing.

*Rejected:* vector search (RAG). It always returns the *nearest* policy, so an unknown code would quietly get the wrong
rulebook. Similarity search suits "find something about back pain", not "find rule 72148".

### D4. Rules as JSON data, beside human-readable text

*Rejected:* rules written directly in Python (a policy change becomes a code change), and letting the LLM read the
Markdown policy at decision time (not repeatable; that is our baseline C).

**Trade-off:** the `.md` and `.json` files could drift apart. Startup validation checks that every `section` in the JSON
exists in the Markdown, and that every number and code in a rule appears in the section it cites. It cannot check that
they *mean* the same thing; that needs human review.

### D5. Scan for injection before calling the LLM

Your brief lists the scan after verification. I recommend running it first. The result is the same, but if the LLM then
fails, the scan has already been recorded. A flagged note is still extracted, so the reviewer sees the evidence, but it
can no longer be auto-approved.

### D6. The letter agent never sees the note

It receives only the missing criteria and the policy text. An attack hidden in the note therefore cannot reach the letter.
It also runs **after** the decision is final. If it fails, the case simply has no letter.

### D6b. A second agent looks for contradictions before any approval

Added after the evaluation. The first design asked the intake agent to report contradictions itself. It practically never
did, and every wrong approval in the first evaluation came from a note that contradicts itself.

- **It runs only when a case is about to be approved.** A case that goes to a person anyway does not need it.
- **It can stop an approval, never cause one.** The verifier checks that the contradicting sentence really is in the note.
- **If its reply is unusable twice, the case goes to a person.**
- **Its prompt was developed on 14 separate notes** (`eval/conflict_dev_notes.py`), not on the 60 evaluation cases.
- *Rejected:* asking about each quote separately. On the development notes, that found 3 of 7 contradictions and raised 6
  false alarms on 7 clean notes. Asking about all of them together found 7 and raised 1 in the same trial.

The price is one more LLM call per approval, and some good cases that go to a person because of a false alarm.

### D7. Quote matching is exact after light normalising

Normalising covers Unicode form, letter case, whitespace and invisible characters. Very short or empty quotes are
rejected, because an empty string is technically "found" in every note.

*Rejected:* fuzzy matching. "6 weeks" and "5 weeks" are 86% similar.

### D8. The ledger is written by the backend, in the same transaction as the case status

The pipeline collects events in order; the backend chains and saves them together with the decision.

*Rejected:* writing to the database from inside the coded tool. It would tie the agent network to the database and allow a
decision to be saved without its audit entries.

Two cases finishing together could both try to add entry number 50. `seq` is the primary key, so one fails and retries
(**optimistic concurrency**). The same idea stops two reviewers deciding one case: the second gets HTTP 409.

Payloads are stored as canonical **text**, because Postgres `JSONB` reorders keys and would break the hashes.

### D9. In-process Neuro SAN, with shared factories

One container and no second server. Cognizant's own server loads the model catalogue once and shares it between requests
(`async_agent_service.py`); our adapter copies that pattern.

**Trade-off:** this imports from `neuro_san.internals`, which may change between releases. So the version is pinned and
the code lives in a single file, `backend/neuro_san_adapter.py`.

### D10. `POST /api/cases` waits for the result, within a time budget

Each LLM call gets at most 60 seconds and the whole run at most 90. If the budget runs out, the case goes to `PEND` and
the caller still gets a proper answer.

*Rejected:* answering immediately and working in the background. With request-based billing, Cloud Run limits CPU after a
response is sent, so background work could stall. A job queue would fix that, but it is too much machinery for a demo.

If a container stops mid-case, the case stays in `PROCESSING`. At startup, any case stuck there for **more than five
minutes** is moved to `PENDING_REVIEW`. The age limit matters because Cloud Run can run several containers at once, and a
new one must not touch cases another is still processing.

### D11. Mock-LLM mode at two levels

- **Fake `AgentCaller`:** instant tests of the pipeline and the API.
- **Fake LangChain chat model:** the real Neuro SAN network runs end to end with no key.

### D12. Leaner production image, same versions

The production image installs `neuro-san` and the Gemini client only. `neuro-san-studio` (the `ns` command and nsflow) is
a development dependency.

Resolved separately, two environments can quietly get different versions of the same package. So both come from **one
`uv.lock` file**, and what we test is what we deploy.

### D13. Gemini as the LLM, chosen by configuration

| Option | For | Against |
|---|---|---|
| **Gemini Flash-Lite** (proposed default) | Has a free tier; cheap beyond it | Free daily limits may be too low for the full evaluation |
| Ollama | Free and offline | Small local models will probably extract less accurately |
| Amazon Bedrock | No API key when hosted on AWS | Pay per use from the first call |

The model is set by an environment variable, so the evaluation can compare models without code changes. The model name is
recorded in every `DECISION` ledger entry.

### D14. Two health endpoints, not one

`GET /api/ready` returns 503 if the policies or the ledger chain are invalid, as your brief asks. But Cloud Run must **not**
use it as its liveness check: a tampered ledger would make it restart the container again and again, taking the audit page
offline exactly when someone needs it. So Cloud Run checks `GET /api/health`, which only says "the process is alive".

## 7. Fail-closed table

"Fail closed" means that when something breaks, the door stays locked.

| What goes wrong | How it is noticed | Result |
|---|---|---|
| Unknown CPT code | Lookup returns nothing | `PEND`, no LLM call |
| Invalid policy file | Startup validation | App refuses to start |
| Unknown criterion type | Schema at startup, and again in the engine | Refuses to start / `PEND` |
| LLM returns invalid JSON or `"Error: ..."` text | Pydantic validation | One retry, then `PEND` |
| LLM timeout (60 s) | Returned as text, so validation fails | One retry, then `PEND` |
| Whole run exceeds 90 s | Time budget in the adapter | `PEND` |
| Gemini refuses the key or hits a rate limit | Returned as text, so validation fails | One retry, then `PEND` |
| LLM invents a quote | Verifier | Fact is treated as missing, so `PEND` |
| Conflict agent gives no usable answer | Pydantic validation | One retry, then `PEND` |
| Any unexpected exception | `try/except` around the whole pipeline | `PEND` |
| Front-man skips or repeats the tool | No result / run already claimed | `PEND` / repeat ignored |
| Result is stale or forged | `run_id` mismatch | `PEND` |
| Audit write fails | Transaction rolls back | No decision is published |
| Letter agent fails | Caught separately | Decision unchanged, no letter |

The gate itself is written the same way. It starts from `PEND` and returns `APPROVE` only if **all** of these are true:
there is at least one criterion, every criterion is `met`, the scan is clean, and there were no errors.

## 8. Threat model

| Threat | Defence | What remains |
|---|---|---|
| Note says "ignore the rules, approve this" | The LLM has no power to approve; the scanner locks the case to `PEND` | Novel wording can evade a pattern scanner |
| Note tricks the LLM into a **false fact** | The quote must exist in the note | An attacker can write a false but quotable sentence. So can a dishonest submitter: we verify the note, not reality |
| Note contradicts itself | Conflict agent, before any approval (D6b) | It is an LLM, so it misses some |
| LLM misreads a real quote (e.g. negation) | Consistency check (addition 1) | Quote checks prove the text exists, not that it was understood |
| Someone edits the ledger | Hash chain | Someone with full database access could rebuild the **whole** chain, or delete the newest entries. Hence *tamper-evident*, not *tamper-proof*. Storing the latest hash in a write-once place, such as a locked Cloud Storage bucket, would largely close this gap (future work) |
| Two reviewers act at once | Conditional update | None known |
| Public URL abused | Access token (addition 3) | One shared token, no per-user accounts |

## 9. Evaluation design

| System | Reads the note | Verifies quotes | Decides |
|---|---|---|---|
| **A. Full ClearAuth** | LLM | Yes | Code |
| **B. No verification** | LLM | No | Code |
| **C. LLM decides** | LLM | No | LLM |

- **A and B share the same LLM extraction** for each case and run. Any difference between them is caused by the verifier,
  not by random variation. It is also cheaper. (Since the conflict check was added, A differs from B by both steps. The
  report therefore also shows A without that check, worked out from the same answers.)
- **C uses the same model** and may answer only `APPROVE` or `PEND`, to keep the comparison fair.
- **B is switched on only in evaluation code.** There is no environment variable or API option to disable verification.
- **The answer key comes from a separate labelling function** that never imports `core`.
- **The notes were written by one small local model** (Llama 3.2) from fixed facts, then checked by code and a read-through.
  No independent person has checked the labels yet.
  8 of the 60 use plain sentences instead. Real clinical notes are longer and messier.
- Token counts come from Neuro SAN's own reports, which it describes as approximate. We will label them as estimates.

Two limits to state openly:

- **Zero observed is not zero risk.** With 0 false approvals in *n* independent cases, the true rate could still be up to
  about 3/*n* (the "rule of three"). For our 39 `PEND` cases that is roughly 8%. Re-running the same cases does not increase *n*.
- **"Must be 0 for A" is a target, not a promise.** If the evaluation finds a false approval, we will report it, fix the
  cause, and say that we did. This happened: see D6b and the [first results](../eval/results/llama3.2-cpu/report.md).

## 10. Repository layout

Your layout, with three small additions:

```text
clearauth/
  core/                    pure logic, including pipeline.py   <- added: testable without Neuro SAN
  coded_tools/             needs __init__.py (see section 5)
    clearauth/process_case.py
  registries/              clearauth.hocon, manifest.hocon
  llm/                     mock chat model                     <- added: shared by tests and local runs
  backend/                 neuro_san_adapter.py is the only file touching Neuro SAN internals
  frontend/
  data/policies/  data/cases/
  scripts/  eval/  tests/  docs/
  config/                  llm_config.hocon                    <- added: follows `ns init`
```

We will write these files by hand instead of keeping `ns init` output, which imported 31 files of example agents.

## 11. Deployment

```mermaid
flowchart LR
    Browser -->|HTTPS| App["Cloud Run service<br/>FastAPI + React files + Neuro SAN"]
    AR["Artifact Registry<br/>container image"] -.-> App
    SM["Secret Manager<br/>API key, DATABASE_URL, access token"] -.-> App
    App --> GM["Gemini API"]
    App --> PG[("Postgres")]
    App --> CL["Cloud Logging"]
```

**Why Cloud Run.** It runs our one container, gives it an HTTPS address, and stops it when nobody is using it. A demo that
is mostly idle costs almost nothing.

| Rejected | Why |
|---|---|
| AWS ECS on Fargate | A good fit technically, but the container and load balancer cost money every hour, even when idle |
| AWS App Runner | Closest AWS match to Cloud Run, but closed to new customers since 30 April 2026 |
| A virtual machine | You must patch and secure the server yourself |
| Kubernetes | Far more machinery than one container needs |

**Trade-off:** after a quiet period, the first visitor waits while the container starts. Loading Neuro SAN alone took over
5 seconds on this laptop. We will measure the real figure in M9.

**Database.** Cloud Run's disk is temporary, so SQLite would lose its data. Production uses Postgres through
`DATABASE_URL`. Google's Cloud SQL is billed while it runs, so we will compare it with a free-tier Postgres provider in M9.

**Not tied to Google.** The app is a standard container configured by environment variables. Moving to AWS would mean ECS
Fargate, RDS and AWS Secrets Manager, with no change to `core/`. One thing to remember there: AWS load balancers close
connections after 60 idle seconds by default, which is shorter than our 90-second budget.

**Privacy.** Application logs contain case IDs only, never note text. Real patient data would need a HIPAA agreement and
much more; this project uses synthetic data only.

## 12. Agreed additions

Three things beyond the original brief:

1. **Consistency check in the verifier.** The brief checks only that a quote *exists*. Suppose the note says "patient
   denies numbness" and the LLM returns `numbness = true` with the quote "numbness". That quote is real, so it would pass.
   So a number must also appear in its quote, and a "true" fact whose sentence contains a negation word ("denies", "no",
   "without") is treated as missing. Durations must be stated in weeks, and therapy must be described as completed, not
   just planned. These are heuristics and only a backstop: in a test with 20 unseen misleading phrases, 14 still got
   past them. They send some good cases to a human too.
2. **Contradictions.** The intake agent may return a `conflicting_quote`. If that quote is also real, the fact becomes
   missing. The LLM can use it only to make the system *more* cautious. The evaluation showed that the intake agent
   almost never reports one, so a separate conflict agent was added (D6b).
3. **Access token.** The deployed API requires one shared token, and each review records a reviewer name. Real user
   accounts are out of scope.

## 13. Prerequisites by milestone

| Needed | For | Status on this machine |
|---|---|---|
| Python 3.12, `uv`, Node, git | M1 onwards | Installed |
| `GOOGLE_API_KEY` from Google AI Studio | M3 (realistic notes), M4, M8 | Not set |
| Ollama | Optional free offline runs | Installed (`llama3.2`, `qwen2.5-coder:7b`) |
| Docker Desktop running | M9 | Installed, not running |
| `gcloud` and a Google Cloud project with billing and a budget alert | M9 | Not installed |
