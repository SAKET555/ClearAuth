"""Turn the evidence into a decision: APPROVE or PEND, never DENY."""

from collections.abc import Sequence

from core.models import CriterionResult, Decision, GateResult, Outcome, ScanResult


def decide(criteria: Sequence[CriterionResult], scan: ScanResult, errors: Sequence[str] = ()) -> GateResult:
    """Approve only if nothing at all stands in the way.

    Fail-closed: the function collects reasons NOT to approve, and an empty list of criteria is itself
    such a reason. APPROVE is what is left when no reason exists.
    """
    reasons = [f"processing error: {error}" for error in errors]
    if scan.flagged:
        reasons.append("possible injection: " + ", ".join(match.pattern for match in scan.matches))
    if not criteria:
        reasons.append("no criteria were checked")
    reasons += [_explain(result) for result in criteria if result.outcome is not Outcome.MET]

    if reasons:
        return GateResult(decision=Decision.PEND, reasons=tuple(reasons))
    return GateResult(decision=Decision.APPROVE)


def _explain(result: CriterionResult) -> str:
    label = "not met" if result.outcome is Outcome.NOT_MET else "missing"
    return f"{label}: {result.description} (§{result.section}): {result.reason}"
