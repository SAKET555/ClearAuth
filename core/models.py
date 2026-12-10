"""Data passed between the steps of the decision path.

A fact changes type as it earns trust: ExtractedFact (what the LLM claimed) becomes VerifiedFact (what
code checked). Only code in `verifier.py` creates the second from the first.
"""

from enum import StrEnum

from pydantic import BaseModel, ConfigDict

FactValue = bool | float | str | None


class Decision(StrEnum):
    """What the machine may decide. There is deliberately no DENY member."""

    APPROVE = "APPROVE"
    PEND = "PEND"


class ReviewAction(StrEnum):
    """What a human reviewer may decide."""

    APPROVE = "APPROVE"
    DENY = "DENY"


class FactStatus(StrEnum):
    """Only VERIFIED counts as evidence. Every other status is treated as missing."""

    VERIFIED = "verified"
    ABSENT = "absent"
    QUOTE_NOT_FOUND = "quote_not_found"
    INCONSISTENT = "inconsistent"
    CONFLICTING = "conflicting"


class Outcome(StrEnum):
    """Result of checking one criterion."""

    MET = "met"
    NOT_MET = "not_met"
    MISSING = "missing"


class Model(BaseModel):
    """Base for pipeline data: cannot be changed after creation, rejects unknown keys and NaN."""

    model_config = ConfigDict(frozen=True, extra="forbid", strict=True, allow_inf_nan=False)


class ExtractedFact(Model):
    """Untrusted output of the intake agent for one field."""

    value: FactValue = None
    quote: str | None = None
    conflicting_quote: str | None = None


class VerifiedFact(Model):
    """One field after checking, with where its evidence sits in the note."""

    value: FactValue
    quote: str | None
    status: FactStatus
    # Start and end position in the original note, so the dashboard can highlight it.
    note_span: tuple[int, int] | None = None


class CriterionResult(Model):
    """One row of the criteria table shown to the reviewer."""

    criterion_id: str
    description: str
    outcome: Outcome
    section: str
    reason: str
    quote: str | None = None


class ScanMatch(Model):
    """One suspicious phrase found in a note."""

    pattern: str
    text: str


class ScanResult(Model):
    """Everything the injection scanner found."""

    matches: tuple[ScanMatch, ...] = ()

    @property
    def flagged(self) -> bool:
        return bool(self.matches)


class GateResult(Model):
    """The machine's decision and, for PEND, why a human is needed."""

    decision: Decision
    reasons: tuple[str, ...] = ()
