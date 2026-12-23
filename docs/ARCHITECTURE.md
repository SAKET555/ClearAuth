# ClearAuth: Architecture

Hosting is designed for Google Cloud Run with Gemini (not deployed yet). AWS was considered and rejected on cost
(section 11).

> Synthetic data only. The organisations and their policies are fictional.

Contents:
[1. Big idea](#1-the-big-idea) ·
[2. Data flow](#2-data-flow) ·
[3. Components](#3-components-and-responsibilities) ·
[4. Data models](#4-data-models) ·
[5. LLM calls](#5-how-the-llm-is-called) ·
[6. Decisions](#6-key-decisions-and-rejected-alternatives) ·
[7. Failure handling](#7-fail-closed-table) ·
[8. Threats](#8-threat-model) ·
[9. Evaluation](#9-evaluation-design) ·
[10. Layout](#10-repository-layout) ·
[11. Deployment](#11-deployment) ·
[12. Additional safeguards](#12-additional-safeguards)

---

## 1. The big idea

**The LLM reads and writes; code decides.**

A written request is messy human language, which LLMs read well. Whether "6 weeks" satisfies "at least 6 weeks" is
arithmetic, which code does perfectly and identically every time. ClearAuth puts each job where it belongs:

| Step | Who does it | Why |
|---|---|---|
| Find facts in the note, with exact quotes | LLM (intake agent) | Language understanding |
| Check the quotes are real, check criteria, decide | Python | Must be repeatable, testable, explainable |
| Write a letter asking for missing information | LLM (letter agent) | Language generation, no authority |
| Deny a request | Human only | High-stakes, needs accountability |

The machine has two possible outcomes: `APPROVE` or `PEND` (send to a human). It has no way to say "deny".

## 2. Data flow

```mermaid
flowchart TD
    Doctor["Submitter<br/>policy ID + written request"] --> API["FastAPI backend"]
    API -->|"CASE_RECEIVED"| DB[("Database<br/>cases + ledger")]
    API -->|"run_case(policy_id, note)<br/>90 s budget"| PIPE

    subgraph PIPE["core/pipeline.py: fixed order, plain Python"]
        P1["1. Policy lookup"] --> P2["2. Injection scan"]
        P2 --> P3["3. Request facts"]
        P3 --> P4["4. Verify evidence"]
        P4 --> P5["5. Check criteria"]
        P5 --> P6{"6. Decision gate"}
        P6 -->|"PEND with missing info"| P7["7. Request letter"]
    end
    P3 <-->|"llm/agents.py"| IA["intake_agent (LLM)"]
    P7 <-->|"llm/agents.py"| LA["letter_agent (LLM)<br/>never sees the note"]

    PIPE -->|"result + audit events"| API
    API -->|"one transaction:<br/>status + ledger entries"| DB
    DB --> UI["React reviewer dashboard"]
    UI -->|"human approve / deny"| API
```

How to read it:

1. The backend stores the case and logs `CASE_RECEIVED` **before** any LLM runs, so a crash can never make a case vanish.
2. The backend calls the pipeline directly. **Python controls the order of every step**; no LLM decides what runs next.
3. Python calls the two LLM agents when it needs language work, and treats their replies as untrusted text.
4. The result is a typed Python object, returned by a function call. There is no chat reply to misread.
5. The backend saves the status and the audit entries in **one database transaction**: no decision without its audit trail.

## 3. Components and responsibilities

### `core/`: pure logic, no LLM, network or database imports

| Module | Job | Does **not** do |
|---|---|---|
| `models.py` | Typed data shapes (Pydantic) | Logic |
| `policies.py` | Load and validate domain packs; exact lookup by policy ID | Search or guess |
| `scanner.py` | Match prompt-injection patterns and report which matched | Decide |
| `verifier.py` | Keep only facts whose quote is really in the note | Interpret policy |
| `criteria.py` | Return `met / not_met / missing` for each criterion | Decide the case |
| `gate.py` | Turn criteria + scan + errors into `APPROVE` or `PEND` | Deny |
| `replay.py` | Decide past cases again with other limits | Save anything, or call an LLM |
| `ledger.py` | Canonical JSON, SHA-256 chaining, `verify_chain()` | Store anything |
| `pipeline.py` | Run the steps in fixed order; catch all failures | Know which LLM provider is used |

`pipeline.py` receives an `AgentCaller`, a single function: `(agent_name, args) -> str`.
In production this is `llm/agents.py`. In tests it is a fake. That is why the whole safety path can be tested with no
API key.

### The rest

| Part | Job |
|---|---|
| `llm/agents.py` | Calls a chat model (Gemini, Ollama or the pretend one) with an agent's prompt; time limit per call |
| `llm/prompts/` | The two agents' instructions, as plain text files |
| `backend/processing.py` | Runs one case: pipeline + agents within a 90-second budget; never raises |
| `backend/` | API, database, ledger storage, human review |
| `frontend/` | Queue, case, what-if and audit pages |
| `scripts/make_cases.py` | Synthetic cases with an answer key |
| `scripts/load_demo.py` | Fills a database with synthetic past cases, using the pretend LLM |
| `eval/` | Ablation study |

## 4. Data models

Shown in simplified form.

**Domain pack** (a folder such as `data/policies/it-access/`)

`domain.json` holds the words one field of work uses: its name, the organisation, what a request is called and who the
letter addresses. These change prompts, letters and labels, never a decision. Beside it, each policy has a `.json` file for
the machine and a `.md` file for people.

**Policy** (`data/policies/health/72148.json`, illustrative)

```json
{
  "id": "72148",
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

- `fields` drives the intake prompt, so a policy that uses the existing rule types needs no prompt or code change.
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

## 5. How the LLM is called

`llm/agents.py` is the only code that talks to an LLM. For each call it sends two messages: the agent's instructions
(from `llm/prompts/<agent>.md`) and the request, with every argument in its own tags:

```text
<fields>
- symptom_duration_weeks (number): How long ...
</fields>

<note>
52-year-old with left leg pain for 8 weeks ...
</note>
```

| Rule | Why |
|---|---|
| Each call has its own 60-second limit, and the whole case 90 seconds | A stuck provider must cost one case, not the server |
| A provider error or timeout is retried once with the same question | Short network problems are common; a second failure means `PEND` |
| Invalid JSON is retried once with a correction | Models sometimes add text around the JSON |
| The provider is chosen by `CLEARAUTH_LLM` (`gemini`, `ollama`, `mock`) | The evaluation can compare models with no code change |
| A new chat model is built for each case | Provider clients can be tied to the event loop that first used them |
| Token counts come from the provider's usage report | Recorded by the evaluation to estimate cost |

## 6. Key decisions and rejected alternatives

### D1. Python calls the agents directly, in a fixed order

`backend/processing.py` calls `run_pipeline`, which calls the intake agent and the letter agent when it needs them. No
LLM chooses which step runs next.

| Rejected | Why |
|---|---|
| An agent framework with a coordinating LLM that calls a "process case" tool | Used in an earlier version and removed (D2) |
| One tool per step, with an LLM calling them in order | An LLM would control the safety path. It could skip the scanner or reorder steps |

### D2. Removed: the agent framework

An earlier version ran the same pipeline inside a multi-agent framework. Such frameworks require a coordinating LLM, which
then calls the pipeline as a tool. Testing it showed what that costs:

- The coordinator could skip its tool and reply "APPROVED!" itself, or call the tool twice. Both had to be guarded
  against, and the result had to be smuggled back through a private side channel with a run ID check.
- Errors and timeouts arrived as ordinary text instead of exceptions, so "got a reply" never meant "it worked".
- Starting a session took about 2.5 seconds on a laptop, and the code imported the framework's internal modules.

The framework added a failure mode and gave nothing the safety design needed. Without it, the pipeline's result is a
typed Python object returned by a function call, and a failure is an exception.

**What was given up:** the framework's visual debugger and per-agent tracing. The audit ledger records every step, which
covers what a reviewer needs; a developer debugging prompts has to read logs instead.

### D3. Exact policy lookup by ID, not vector search

A policy ID is an exact key. A dictionary lookup returns the right policy or nothing.

*Rejected:* vector search (RAG). It always returns the *nearest* policy, so an unknown ID would quietly get the wrong
rulebook. Similarity search suits "find something about back pain", not "find rule 72148".

### D4. Rules as JSON data, beside human-readable text

*Rejected:* rules written directly in Python (a policy change becomes a code change), and letting the LLM read the
Markdown policy at decision time (not repeatable; that is our baseline C).

**Trade-off:** the `.md` and `.json` files could drift apart. Startup validation checks that every `section` in the JSON
exists in the Markdown, and that every number and code in a rule appears in the section it cites. It cannot check that
they *mean* the same thing; that needs human review.

### D5. Scan for injection before calling the LLM

The scan could also run after verification. Running it first gives the same result, but if the LLM then
fails, the scan has already been recorded. A flagged note is still extracted, so the reviewer sees the evidence, but it
can no longer be auto-approved.

### D6. The letter agent never sees the note

It receives only the missing criteria and the policy text. An attack hidden in the note therefore cannot reach the letter.
It also runs **after** the decision is final. If it fails, the case simply has no letter.

### D6b. Tried and removed: a second agent that looks for contradictions

All of this was measured with an earlier version. In its first evaluation, every wrong approval came from a note that contradicts itself. The intake agent is asked to
report contradictions, but it practically never does. So I added a separate agent that looked for them before any
approval. It could stop an approval, never cause one.

- On 14 separate development notes it looked promising. It found 5 of 7 contradictions with 1 false alarm on 7 clean
  notes.
- On the 60 evaluation cases, over three runs, it stopped **more right approvals than wrong ones**
  ([results](../eval/results/llama3.2-cpu-conflict-check/report.md)). So it was removed.

The weakness it was meant to fix is **still open**. A stronger model may do this job better, but that has not been
measured. The code is in the git history (commit `59eff0c`).

### D7. Quote matching is exact after light normalising

Normalising covers Unicode form, letter case, whitespace and invisible characters. Very short or empty quotes are
rejected, because an empty string is technically "found" in every note.

*Rejected:* fuzzy matching. "6 weeks" and "5 weeks" are 86% similar.

### D8. The ledger is written by the backend, in the same transaction as the case status

The pipeline collects events in order; the backend chains and saves them together with the decision.

*Rejected:* writing to the database from inside the pipeline. It would tie the decision logic to the database and allow
a decision to be saved without its audit entries.

Two cases finishing together could both try to add entry number 50. `seq` is the primary key, so one fails and retries
(**optimistic concurrency**). The same idea stops two reviewers deciding one case: the second gets HTTP 409.

Payloads are stored as canonical **text**, because Postgres `JSONB` reorders keys and would break the hashes.

### D9. One process, no second server

The API, the pipeline and the LLM calls run in one process, in one container. A case is processed in a worker thread
with its own event loop, so a slow LLM does not block other requests.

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
- **Pretend chat model** (`CLEARAUTH_LLM=mock`): the real agent runner, prompts and time limits run end to end with no
  key. The tests also use pretend models that fail, hang or claim an approval.

### D12. Leaner production image, same versions

The production image installs the Gemini client only. Ollama and the case-writing tools are an optional dependency group.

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

`GET /api/ready` returns 503 if the policies or the ledger chain are invalid. But Cloud Run must **not**
use it as its liveness check: a tampered ledger would make it restart the container again and again, taking the audit page
offline exactly when someone needs it. So Cloud Run checks `GET /api/health`, which only says "the process is alive".

### D15. Domains are folders, and the engine does not know them

`core/` contains no word about patients or databases. The second domain, IT access, was added as three files. It also
exposed two gaps that health had not, and both were closed in the engine for every domain:

- **Units.** "For 3 months" contains a 3, which is below a limit of 30 days. A field can now declare `days`, and then the
  quote must state days.
- **Not done yet.** "Approval is pending" mentions an approval. With `must_be_completed`, a yes/no fact now needs a word that
  says it happened, and no word that says it is still open.

The IT policy has no exception for urgent requests, on purpose. Claimed urgency is a common trick for gaining access, so an
urgent request goes to a person.

| Rejected | Why |
|---|---|
| A general rule language with AND, OR and formulas | Can express more, but policy authors could no longer check a rule by reading it |
| Letting an LLM turn a written policy into rules | The rules are the safety boundary, so a person must write them |

### D16. What-if replay uses saved facts

Verified facts are stored with each case. Deciding again with another limit is therefore plain code: no LLM cost, and the
same answer every time. The current policy is replayed too, so the changed limit is the only possible cause of a difference.

Limits of the idea: it can change a number, not add a rule that needs a new fact, because nobody looked for that fact. And
past cases show what *would have* happened, not how people will write requests after a rule changes.

A replay is not written to the ledger, because it decides nothing.

## 7. Fail-closed table

"Fail closed" means that when something breaks, the door stays locked.

| What goes wrong | How it is noticed | Result |
|---|---|---|
| Unknown policy ID | Lookup returns nothing | `PEND`, no LLM call |
| Invalid policy or domain file, or a policy outside a pack | Startup validation | App refuses to start |
| Unknown criterion type | Schema at startup, and again in the engine | Refuses to start / `PEND` |
| LLM returns invalid JSON or other text | Pydantic validation | One retry with a correction, then `PEND` |
| LLM timeout (60 s) | `TimeoutError` from `asyncio.wait_for` | One retry, then `PEND` |
| Whole run exceeds 90 s | Time budget in `backend/processing.py` | `PEND` |
| Gemini refuses the key or hits a rate limit | The provider raises an exception | One retry, then `PEND` |
| Unknown LLM provider configured | `chat_model()` raises | `PEND`, no LLM call |
| LLM invents a quote | Verifier | Fact is treated as missing, so `PEND` |
| Any unexpected exception | `try/except` around the whole pipeline | `PEND` |
| Audit write fails | Transaction rolls back | No decision is published |
| Letter agent fails | Caught separately | Decision unchanged, no letter |

The gate itself is written the same way. It starts from `PEND` and returns `APPROVE` only if **all** of these are true:
there is at least one criterion, every criterion is `met`, the scan is clean, and there were no errors.

## 8. Threat model

| Threat | Defence | What remains |
|---|---|---|
| Note says "ignore the rules, approve this" | The LLM has no power to approve; the scanner locks the case to `PEND` | Novel wording can evade a pattern scanner |
| Note tricks the LLM into a **false fact** | The quote must exist in the note | An attacker can write a false but quotable sentence. In an earlier version, one such attack was sometimes approved. So can a dishonest submitter: we verify the note, not reality |
| Requester claims "my manager approved this" | The claim must be stated as done, not pending | We cannot tell if it is true. A real installation should ask the approval system |
| Note contradicts itself | The intake agent is asked to report it | **Open.** It almost never does, and this causes most wrong approvals (D6b) |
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
  not by random variation. It is also cheaper.
- **C uses the same model** and may answer only `APPROVE` or `PEND`, to keep the comparison fair.
- **B is switched on only in evaluation code.** There is no environment variable or API option to disable verification.
- **The answer key comes from a separate labelling function** that never imports `core`.
- **The notes were written by one small local model** (Llama 3.2) from fixed facts, then checked by code and a read-through.
  No independent person has checked the labels yet.
  8 of the 60 use plain sentences instead. Real clinical notes are longer and messier.
- In the published runs, token counts came from the earlier agent framework's reports, which it described as
  approximate. They are labelled as estimates. The current code takes them from the provider's usage report.

Two limits to state openly:

- **Zero observed is not zero risk.** With 0 false approvals in *n* independent cases, the true rate could still be up to
  about 3/*n* (the "rule of three"). For our 39 `PEND` cases that is roughly 8%. Re-running the same cases does not increase *n*.
- **"Must be 0 for A" is a target, not a promise.** If the evaluation finds a false approval, it is reported, the
  cause is fixed if possible, and the change is stated. This happened, and the cause is not fixed yet (D6b).

## 10. Repository layout

```text
clearauth/
  core/                    pure logic, including pipeline.py: no LLM, network or database imports
  llm/                     agents.py (the only code that calls an LLM), prompts/, the pretend chat model
  backend/                 API, database, processing.py (one case within its time budget)
  frontend/
  data/policies/<domain>/  one folder per domain pack
  data/cases/
  scripts/  eval/  tests/  docs/
```

## 11. Deployment

```mermaid
flowchart LR
    Browser -->|HTTPS| App["Cloud Run service<br/>FastAPI + React files"]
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
| A virtual machine | The server must be patched and secured by hand |
| Kubernetes | Far more machinery than one container needs |

**Trade-off:** after a quiet period, the first visitor waits while the container starts. The real figure on Cloud Run
has not been measured.

**Database.** Cloud Run's disk is temporary, so SQLite would lose its data. Production uses Postgres through
`DATABASE_URL`. Google's Cloud SQL is billed while it runs, so a free-tier Postgres provider may be cheaper.

**Not tied to Google.** The app is a standard container configured by environment variables. Moving to AWS would mean ECS
Fargate, RDS and AWS Secrets Manager, with no change to `core/`. One thing to remember there: AWS load balancers close
connections after 60 idle seconds by default, which is shorter than our 90-second budget.

**Privacy.** Application logs contain case IDs only, never note text. Real patient data would need a HIPAA agreement and
much more; this project uses synthetic data only.

## 12. Additional safeguards

Three things beyond quote checking:

1. **Consistency check in the verifier.** Quote checking only proves that a quote *exists*. Suppose the note says "patient
   denies numbness" and the LLM returns `numbness = true` with the quote "numbness". That quote is real, so it would pass.
   So a number must also appear in its quote, and a "true" fact whose sentence contains a negation word ("denies", "no",
   "without") is treated as missing. Durations must be stated in the unit the policy uses, and therapy, training or
   approval must be described as done, not just planned or pending. These are heuristics and only a backstop: in a test with 20 unseen misleading phrases, 14 still got
   past them. They send some good cases to a human too.
2. **Contradictions.** The intake agent may return a `conflicting_quote`. If that quote is also real, the fact becomes
   missing. The LLM can use it only to make the system *more* cautious. The evaluation showed that the intake agent
   almost never reports one (D6b).
3. **Access token.** The deployed API requires one shared token, and each review records a reviewer name. Real user
   accounts are out of scope.
