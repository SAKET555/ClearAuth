"""Small builders shared by the tests."""

from backend.app import POLICY_DIR
from core.models import CriterionResult, ExtractedFact, FactStatus, FactValue, Outcome, VerifiedFact
from core.policies import load_policies
from core.policy_schema import Policy

POLICIES: dict[str, Policy] = {
    policy_id: loaded.policy for policy_id, loaded in load_policies(POLICY_DIR).items()
}


def claim(value: FactValue, quote: str | None, conflicting_quote: str | None = None) -> ExtractedFact:
    """What the LLM says it found."""
    return ExtractedFact(value=value, quote=quote, conflicting_quote=conflicting_quote)


def verified(value: FactValue, quote: str = "some quote") -> VerifiedFact:
    return VerifiedFact(value=value, quote=quote, status=FactStatus.VERIFIED)


def result(outcome: Outcome) -> CriterionResult:
    return CriterionResult(
        criterion_id="c", description="A rule", outcome=outcome, section="2.1", reason="because"
    )
