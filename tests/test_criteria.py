"""Every criterion type: met, not met, boundary and missing."""

import pytest

from core.criteria import check_criteria
from core.models import CriterionResult, FactStatus, FactValue, Outcome, VerifiedFact
from core.policy_schema import BaseCriterion
from tests.helpers import POLICIES, verified

MET, NOT_MET, MISSING = Outcome.MET, Outcome.NOT_MET, Outcome.MISSING


def check(policy_id: str, criterion_id: str, facts: dict[str, VerifiedFact]) -> CriterionResult:
    return next(r for r in check_criteria(POLICIES[policy_id], facts) if r.criterion_id == criterion_id)


Rule = tuple[str, str, str, str, list[tuple[FactValue, Outcome]]]
RULES: list[Rule] = [
    (
        "min_duration_weeks",
        "72148",
        "symptom_duration",
        "symptom_duration_weeks",
        [(6, MET), (5.9, NOT_MET), (20, MET)],
    ),
    ("fact_true", "72148", "neurologic_exam", "neurologic_exam_documented", [(True, MET), (False, NOT_MET)]),
    (
        "any_of",
        "72148",
        "covered_diagnosis",
        "diagnosis_code",
        [("M54.16", MET), ("m54.16", MET), ("M54.5", NOT_MET)],
    ),
    (
        "max_count",
        "97110",
        "request_size",
        "additional_visits_requested",
        [(12, MET), (13, NOT_MET), (-1, NOT_MET)],
    ),
    (
        "age_range",
        "29881",
        "patient_age",
        "patient_age",
        [(18, MET), (70, MET), (17, NOT_MET), (71, NOT_MET)],
    ),
]
CASES = [
    (policy_id, rule, field, value, want)
    for _, policy_id, rule, field, cases in RULES
    for value, want in cases
]


@pytest.mark.parametrize(("policy_id", "criterion", "field", "value", "expected"), CASES)
def test_each_rule_type(
    policy_id: str, criterion: str, field: str, value: FactValue, expected: Outcome
) -> None:
    assert check(policy_id, criterion, {field: verified(value)}).outcome is expected


@pytest.mark.parametrize(
    ("policy_id", "criterion", "field"), [(r[1], r[2], r[3]) for r in RULES], ids=[r[0] for r in RULES]
)
@pytest.mark.parametrize("status", [s for s in FactStatus if s is not FactStatus.VERIFIED])
def test_unverified_facts_are_always_missing(
    policy_id: str, criterion: str, field: str, status: FactStatus
) -> None:
    perfect_value: dict[str, FactValue] = {"diagnosis_code": "M54.16", "neurologic_exam_documented": True}
    fact = VerifiedFact(value=perfect_value.get(field, 12), quote="x", status=status)
    assert check(policy_id, criterion, {field: fact}).outcome is MISSING


def test_no_facts_at_all_means_everything_is_missing() -> None:
    assert {r.outcome for r in check_criteria(POLICIES["72148"], {})} == {MISSING}


@pytest.mark.parametrize("duration", [None, 1])
def test_red_flag_waives_the_waiting_period(duration: float | None) -> None:
    facts = {"cauda_equina_symptoms": verified(True, "saddle numbness")}
    if duration is not None:
        facts["symptom_duration_weeks"] = verified(duration)
    result = check("72148", "symptom_duration", facts)
    assert (result.outcome, result.section, result.quote) == (MET, "3.1", "saddle numbness")


def test_red_flag_waives_nothing_else() -> None:
    facts = {"cauda_equina_symptoms": verified(True)}
    assert check("72148", "covered_diagnosis", facts).outcome is MISSING


@pytest.mark.parametrize("status", [s for s in FactStatus if s is not FactStatus.VERIFIED])
def test_unverified_red_flag_waives_nothing(status: FactStatus) -> None:
    facts = {
        "cauda_equina_symptoms": VerifiedFact(value=True, quote="x", status=status),
        "symptom_duration_weeks": verified(1),
    }
    assert check("72148", "symptom_duration", facts).outcome is NOT_MET


def test_wrong_value_type_cannot_satisfy_a_rule() -> None:
    assert check("97110", "request_size", {"additional_visits_requested": verified(True)}).outcome is MISSING


def test_unknown_rule_type_is_never_met() -> None:
    """Validation already refuses such a policy. This proves that the engine is safe on its own too."""
    strange = BaseCriterion(id="x", description="An unknown rule", field="diagnosis_code", section="2.1")
    policy = POLICIES["72148"].model_copy(update={"criteria": [strange]})
    assert [r.outcome for r in check_criteria(policy, {"diagnosis_code": verified("M54.16")})] == [MISSING]
