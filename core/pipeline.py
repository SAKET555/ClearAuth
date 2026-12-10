"""Run one case through every step, in a fixed order that no LLM can change.

The LLMs are reached through `AgentCaller`. In production that is Neuro SAN; in tests it is a small fake,
so the whole safety path can be tested without a key.
"""

from collections.abc import Mapping
from typing import Protocol

from pydantic import Field, JsonValue

from core.conflicts import add_conflicts, describe_claims, find_claims, parse_conflicts
from core.criteria import check_criteria
from core.gate import decide
from core.intake import describe_fields, parse_facts
from core.ledger import EventType
from core.models import (
    CriterionResult,
    Decision,
    ExtractedFact,
    GateResult,
    Model,
    Outcome,
    ScanResult,
    VerifiedFact,
)
from core.policies import LoadedPolicy
from core.policy_schema import Policy
from core.scanner import scan_note
from core.verifier import verify_facts

INTAKE_AGENT = "intake_agent"
LETTER_AGENT = "letter_agent"
CONFLICT_AGENT = "conflict_agent"
MAX_LETTER_LENGTH = 4000
_CORRECTION = (
    "Your last reply was not valid. Reply with one JSON object only. Every field name must have its own "
    "object with value, quote and conflicting_quote."
)
_CONFLICT_CORRECTION = (
    "Your last reply was not valid. Reply with one JSON object only, with every statement's name as a key."
)


class AgentCaller(Protocol):
    """The only way this module can reach an LLM."""

    async def __call__(self, agent: str, args: dict[str, str], /) -> str: ...


class AuditEvent(Model):
    """One step to record. The backend adds the time and links it into the hash chain."""

    event_type: EventType
    actor: str
    payload: dict[str, JsonValue]


class PipelineResult(Model):
    """Everything known about a case after the machine has finished with it."""

    run_id: str
    decision: Decision
    reasons: tuple[str, ...]
    criteria: tuple[CriterionResult, ...] = ()
    extracted: dict[str, ExtractedFact] = Field(default_factory=dict)
    facts: dict[str, VerifiedFact] = Field(default_factory=dict)
    scan: ScanResult = ScanResult()
    letter: str | None = None
    events: tuple[AuditEvent, ...] = ()


async def run_pipeline(
    *,
    run_id: str,
    cpt: str,
    note: str,
    policies: Mapping[str, LoadedPolicy],
    call_agent: AgentCaller,
    model: str,
) -> PipelineResult:
    """Process one case. Any failure, expected or not, ends in PEND (fail-closed)."""
    try:
        return await _run(run_id, cpt, note, policies, call_agent, model)
    except Exception as error:
        # Only the type is recorded: an error message could contain parts of the note.
        return failed_result(run_id, f"unexpected {type(error).__name__}")


def failed_result(run_id: str, problem: str) -> PipelineResult:
    """The answer when there is no trustworthy answer."""
    gate = decide([], ScanResult(), [problem])
    event = _event(EventType.DECISION, "gate", decision=gate.decision, reasons=list(gate.reasons))
    return PipelineResult(run_id=run_id, decision=gate.decision, reasons=gate.reasons, events=(event,))


async def _run(
    run_id: str,
    cpt: str,
    note: str,
    policies: Mapping[str, LoadedPolicy],
    call_agent: AgentCaller,
    model: str,
) -> PipelineResult:
    # Scan first, so the warning is on record even if an LLM fails later.
    scan = scan_note(note)
    events = [_event(EventType.INJECTION_SCAN, "scanner", matches=[m.model_dump() for m in scan.matches])]
    extracted: dict[str, ExtractedFact] = {}
    facts: dict[str, VerifiedFact] = {}
    criteria: list[CriterionResult] = []
    errors: list[str] = []

    loaded = policies.get(cpt)
    if loaded is None:
        errors.append(f"no policy for procedure {cpt}")
    else:
        found = await _extract(loaded.policy, note, call_agent)
        if found is None:
            errors.append("the intake agent gave no usable answer")
        else:
            extracted = found
            events.append(_event(EventType.FACTS_EXTRACTED, INTAKE_AGENT, facts=_dump(extracted)))
            facts = verify_facts(loaded.policy, note, extracted)
            events.append(_event(EventType.FACTS_VERIFIED, "verifier", facts=_dump(facts)))
            criteria = check_criteria(loaded.policy, facts)
            rows: list[JsonValue] = [c.model_dump(mode="json") for c in criteria]
            events.append(_event(EventType.CRITERIA_CHECKED, "criteria_engine", criteria=rows))

    gate = decide(criteria, scan, errors)
    if loaded and gate.decision is Decision.APPROVE:
        # Only before an approval: a case that goes to a person anyway does not need a second opinion.
        conflicts = await _find_conflicts(find_claims(criteria, facts), note, call_agent)
        events.append(_event(EventType.CONFLICT_CHECK, CONFLICT_AGENT, conflicts=_json(conflicts)))
        if conflicts is None:
            errors.append("the conflict check gave no usable answer")
        else:
            facts = verify_facts(loaded.policy, note, add_conflicts(extracted, conflicts))
            criteria = check_criteria(loaded.policy, facts)
        gate = decide(criteria, scan, errors)
    events.append(_decision_event(gate, loaded, model))
    letter = await _write_letter(loaded, criteria, call_agent) if loaded else None
    return PipelineResult(
        run_id=run_id,
        decision=gate.decision,
        reasons=gate.reasons,
        criteria=tuple(criteria),
        extracted=extracted,
        facts=facts,
        scan=scan,
        letter=letter,
        events=tuple(events),
    )


async def _extract(policy: Policy, note: str, call_agent: AgentCaller) -> dict[str, ExtractedFact] | None:
    """Ask the intake agent, with one retry. None means both replies were unusable."""
    args = {"fields": describe_fields(policy), "clinical_note": note}
    for _ in range(2):
        try:
            return parse_facts(policy, await call_agent(INTAKE_AGENT, args))
        except ValueError:
            args = args | {"correction": _CORRECTION}
    return None


async def _find_conflicts(
    claims: dict[str, str], note: str, call_agent: AgentCaller
) -> dict[str, str] | None:
    """Ask for sentences that contradict our evidence, with one retry. None means no usable answer."""
    args = {"statements": describe_claims(claims), "clinical_note": note}
    for _ in range(2):
        try:
            return parse_conflicts(claims, await call_agent(CONFLICT_AGENT, args))
        except ValueError:
            args = args | {"correction": _CONFLICT_CORRECTION}
    return None


async def _write_letter(
    loaded: LoadedPolicy, criteria: list[CriterionResult], call_agent: AgentCaller
) -> str | None:
    """Ask for a letter about what is missing. The decision is final, so failure only costs the letter."""
    unresolved = [c for c in criteria if c.outcome is not Outcome.MET]
    if not unresolved:
        return None
    # Only policy text goes in. Nothing from the note does, so an attack in the note cannot reach the letter.
    items = "\n".join(
        f"- {c.description}. Status: {c.outcome.value.replace('_', ' ')}. "
        f"Policy section {c.section}: {' '.join(loaded.sections[c.section].lstrip('# ').split())}"
        for c in unresolved
    )
    try:
        reply = await call_agent(LETTER_AGENT, {"procedure": loaded.policy.title, "open_items": items})
    except Exception:
        return None
    letter = reply.strip()
    # Neuro SAN returns failures as text, so check that this looks like a letter.
    return letter if letter.startswith("Dear") and len(letter) <= MAX_LETTER_LENGTH else None


def _decision_event(gate: GateResult, loaded: LoadedPolicy | None, model: str) -> AuditEvent:
    """Record which rules and which model were in force, so the decision can be explained later."""
    return _event(
        EventType.DECISION,
        "gate",
        decision=gate.decision,
        reasons=list(gate.reasons),
        policy_version=loaded.policy.version if loaded else None,
        policy_sha256=loaded.sha256 if loaded else None,
        model=model,
    )


def _event(event_type: EventType, actor: str, **payload: JsonValue) -> AuditEvent:
    return AuditEvent(event_type=event_type, actor=actor, payload=payload)


def _json(conflicts: dict[str, str] | None) -> JsonValue:
    """The same data, typed as JSON."""
    return None if conflicts is None else {**conflicts}


def _dump(facts: Mapping[str, ExtractedFact | VerifiedFact]) -> dict[str, JsonValue]:
    return {name: fact.model_dump(mode="json") for name, fact in facts.items()}
