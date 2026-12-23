"""What if a rule had been different? Decide past cases again, with a changed limit.

No LLM is needed. The facts were checked and saved when each case arrived, and from there on a decision is
plain code. So a replay is instant, gives the same answer every time, and changes nothing that is stored.
"""

from collections.abc import Mapping

from core.criteria import Facts, check_criteria
from core.gate import decide
from core.models import GateResult, ScanResult
from core.policy_schema import Criterion, MaxCount, MinDurationWeeks, Policy


def limit_of(criterion: Criterion) -> float | None:
    """The one number a what-if question may change, or None if the rule has no such number."""
    match criterion:
        case MinDurationWeeks():
            return criterion.min_weeks
        case MaxCount():
            return criterion.max_count
        case _:
            return None


def with_limits(policy: Policy, limits: Mapping[str, float]) -> Policy:
    """A copy of the policy with other limits, or ValueError if a change makes no sense."""
    adjustable = {c.id for c in policy.criteria if limit_of(c) is not None}
    if unknown := sorted(limits.keys() - adjustable):
        raise ValueError(f"no adjustable limit called {', '.join(unknown)}")
    data = policy.model_dump()
    for criterion in data["criteria"]:
        name = "min_weeks" if "min_weeks" in criterion else "max_count"
        limit = limits.get(criterion["id"])
        if limit is not None and limit != criterion[name]:
            # The description still states the old limit, so the reason must also show the new one.
            criterion["description"] += f" (what if: {limit:g})"
            criterion[name] = int(limit) if limit == int(limit) else limit
    # Validated again from the start, so a limit that a policy file could not contain is refused here too.
    return Policy.model_validate(data)


def decide_again(policy: Policy, facts: Facts, scan: ScanResult) -> GateResult:
    """The same two steps that decided the case the first time."""
    return decide(check_criteria(policy, facts), scan)
