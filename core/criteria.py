"""Check verified facts against a policy, one criterion at a time.

Three outcomes, not two: "the note shows 3 weeks" (not met) and "the note does not say" (missing) need
different follow-up from the person who asked.
"""

from core.models import CriterionResult, FactStatus, FactValue, Outcome, VerifiedFact
from core.policy_schema import (
    AgeRange,
    AnyOf,
    Bypass,
    Criterion,
    FactTrue,
    MaxCount,
    MinDurationWeeks,
    Policy,
)
from core.text import normalise

Facts = dict[str, VerifiedFact]

_WHY_MISSING = {
    FactStatus.ABSENT: "not stated in the note",
    FactStatus.QUOTE_NOT_FOUND: "the quoted evidence is not in the note",
    FactStatus.INCONSISTENT: "the quoted evidence does not clearly support the extracted value",
    FactStatus.CONFLICTING: "the note contains conflicting statements",
}


def check_criteria(policy: Policy, facts: Facts) -> list[CriterionResult]:
    """Evaluate every criterion, in policy order."""
    return [_check(criterion, facts) for criterion in policy.criteria]


def _check(criterion: Criterion, facts: Facts) -> CriterionResult:
    outcome, reason, quote = _evaluate(criterion, facts.get(criterion.field))
    section = criterion.section
    if outcome is not Outcome.MET and criterion.bypass_if_any:
        waiver = _find_waiver(criterion.bypass_if_any, facts)
        if waiver:
            name, quote = waiver
            outcome, section = Outcome.MET, criterion.bypass_if_any.section
            reason = f"waived because of {_readable(name)}"
    return CriterionResult(
        criterion_id=criterion.id,
        description=criterion.description,
        outcome=outcome,
        section=section,
        reason=reason,
        quote=quote,
    )


def _evaluate(criterion: Criterion, fact: VerifiedFact | None) -> tuple[Outcome, str, str | None]:
    if fact is None:
        return Outcome.MISSING, _WHY_MISSING[FactStatus.ABSENT], None
    if fact.status is not FactStatus.VERIFIED:
        return Outcome.MISSING, _WHY_MISSING[fact.status], fact.quote
    satisfied = _is_satisfied(criterion, fact.value)
    if satisfied is None:
        return Outcome.MISSING, "this rule cannot be checked automatically", fact.quote
    outcome = Outcome.MET if satisfied else Outcome.NOT_MET
    return outcome, f"{_readable(criterion.field)}: {_show(fact.value)}", fact.quote


def _is_satisfied(criterion: Criterion, value: FactValue) -> bool | None:
    """Apply the rule. None means "cannot tell", for an unknown rule or an unexpected type (fail-closed)."""
    match criterion, value:
        case FactTrue(), bool():
            return value
        case AnyOf(), str():
            return normalise(value) in {normalise(code) for code in criterion.allowed}
        # bool must be caught before the number cases, because Python treats True as 1.
        case _, bool():
            return None
        case MinDurationWeeks(), int() | float():
            return value >= criterion.min_weeks
        case MaxCount(), int() | float():
            return 0 <= value <= criterion.max_count
        case AgeRange(), int() | float():
            return criterion.min_age <= value <= criterion.max_age
        case _:
            return None


def _find_waiver(bypass: Bypass, facts: Facts) -> tuple[str, str | None] | None:
    """Return the first verified reason to waive a criterion, with its quote."""
    for name in bypass.fields:
        fact = facts.get(name)
        if fact and fact.status is FactStatus.VERIFIED and fact.value is True:
            return name, fact.quote
    return None


def _readable(field: str) -> str:
    return field.replace("_", " ")


def _show(value: FactValue) -> str:
    if isinstance(value, bool):
        return "yes" if value else "no"
    return f"{value:g}" if isinstance(value, int | float) else str(value)
