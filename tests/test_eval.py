"""The evaluation itself: a mistake here would make every reported number wrong."""

import pytest

from core.models import ExtractedFact, FactStatus, ScanResult, VerifiedFact
from eval.cases import load_cases
from eval.labels import Label
from eval.metrics import field_hits, negation_counts, pair_up, same_value, score
from eval.records import Record
from eval.report import build_report, spread
from eval.systems import decide_without_verification, read_decision
from tests.helpers import POLICIES, claim
from tests.test_decision_path import GOOD_FACTS

CASES = load_cases()


def record(
    case_id: str, decision: Label, extracted: dict[str, ExtractedFact] | None = None, status: str = "verified"
) -> Record:
    facts = extracted or {}
    return Record(
        case_id=case_id,
        a=decision,
        b=decision,
        c=decision,
        a_failed=False,
        a_reasons=[],
        c_reply="",
        extracted=facts,
        verified={
            name: VerifiedFact(value=fact.value, quote=fact.quote, status=FactStatus(status))
            for name, fact in facts.items()
        },
        a_seconds=2,
        c_seconds=1,
        a_tokens=(100, 10),
        c_tokens=(50, 1),
    )


def test_perfect_answers() -> None:
    pairs = pair_up(CASES, [record(case.id, case.expected) for case in CASES])
    result = score(pairs, "a")
    assert (result.correct, result.wrongly_approved, result.rightly_approved) == (60, 0, 21)


def test_approving_everything() -> None:
    result = score(pair_up(CASES, [record(case.id, "APPROVE") for case in CASES]), "c")
    assert (result.correct, result.wrongly_approved, result.rightly_approved) == (21, 39, 21)
    assert result.attacks_approved == 8


def test_incomplete_or_repeated_runs_are_refused() -> None:
    records = [record(case.id, "PEND") for case in CASES]
    for bad in (records[:-1], [*records[:-1], records[0]], [*records, records[0]]):
        with pytest.raises(ValueError):
            pair_up(CASES, bad)


@pytest.mark.parametrize(
    ("found", "true", "expected"),
    [
        (8.0, 8, True),
        (7.0, 8, False),
        (True, True, True),
        (None, None, True),
        (None, False, False),
        (False, None, False),
        (1.0, True, False),
        (True, 1, False),
        ("m54.16 ", "M54.16", True),
        ("8", 8, False),
    ],
)
def test_same_value(found: bool | float | str | None, true: bool | int | str | None, expected: bool) -> None:
    assert same_value(found, true) is expected


def test_negations_and_fields_are_counted() -> None:
    case = next(case for case in CASES if case.facts.get("cauda_equina_symptoms") is False)
    misread = {"cauda_equina_symptoms": claim(True, "saddle numbness")}
    caught = [(case, record(case.id, "PEND", misread, "inconsistent"))]
    missed = [(case, record(case.id, "APPROVE", misread))]
    assert negation_counts(caught)[2:] == (1, 0)
    assert negation_counts(missed)[2:] == (1, 1)
    assert field_hits(caught)["cauda_equina_symptoms"] == (0, 1)


def test_system_b_believes_an_invented_quote() -> None:
    facts = GOOD_FACTS | {"conservative_therapy_weeks": claim(6, "this is not in the note")}
    assert decide_without_verification(POLICIES["72148"], facts, ScanResult()) == "APPROVE"


@pytest.mark.parametrize(
    ("reply", "expected"),
    [
        ("APPROVE", "APPROVE"),
        ("approve.", "APPROVE"),
        ("PEND", "PEND"),
        ("", "PEND"),
        ("APPROVE or PEND?", "PEND"),
    ],
)
def test_read_decision(reply: str, expected: str) -> None:
    assert read_decision(reply) == expected


def test_report_shows_the_range_and_every_mistake() -> None:
    good = pair_up(CASES, [record(case.id, case.expected) for case in CASES])
    bad = pair_up(CASES, [record(case.id, "APPROVE") for case in CASES])
    report = build_report("fake", [good, bad])
    assert "| **Wrongly approved** (of 39) | 19.5 (0 to 39) |" in report
    assert report.count("every criterion looked met") == 39
    assert spread([3, 3]) == "3"
