"""The verifier: a fact counts only if the note contains it and clearly says it."""

import pytest

from core.models import FactStatus, FactValue
from core.verifier import verify_facts
from tests.helpers import POLICIES, claim

MRI = POLICIES["72148"]
VERIFIED, INCONSISTENT = FactStatus.VERIFIED, FactStatus.INCONSISTENT


def status(
    field: str, note: str, value: FactValue, quote: str | None, conflicting: str | None = None
) -> FactStatus:
    for policy in POLICIES.values():
        if field in policy.fields:
            return verify_facts(policy, note, {field: claim(value, quote, conflicting)})[field].status
    raise KeyError(field)


def test_real_quote_is_verified_with_its_position() -> None:
    note = "Low back pain for 8 weeks."
    fact = verify_facts(MRI, note, {"symptom_duration_weeks": claim(8, "pain for 8 weeks")})[
        "symptom_duration_weeks"
    ]
    assert fact.status is VERIFIED
    assert fact.note_span is not None
    assert note[slice(*fact.note_span)] == "pain for 8 weeks"


@pytest.mark.parametrize("quote", ["pain for 9 weeks", "", "  ", "8", "​​​"])
def test_invented_empty_or_tiny_quote_is_rejected(quote: str) -> None:
    assert status("symptom_duration_weeks", "Back pain for 8 weeks.", 8, quote) is FactStatus.QUOTE_NOT_FOUND


@pytest.mark.parametrize(("value", "quote"), [(None, "8 weeks"), (8, None), (None, None)])
def test_incomplete_claim_is_absent(value: FactValue, quote: str | None) -> None:
    assert status("symptom_duration_weeks", "Back pain for 8 weeks.", value, quote) is FactStatus.ABSENT


def test_every_policy_field_gets_a_result_and_invented_fields_are_dropped() -> None:
    facts = verify_facts(MRI, "Back pain.", {"approved": claim(True, "Back pain")})
    assert set(facts) == set(MRI.fields)
    assert {fact.status for fact in facts.values()} == {FactStatus.ABSENT}


def test_real_contradiction_is_conflicting() -> None:
    note = "Pain for 8 weeks. Later: pain began 2 weeks ago."
    assert (
        status("symptom_duration_weeks", note, 8, "Pain for 8 weeks", "2 weeks ago") is FactStatus.CONFLICTING
    )


def test_invented_contradiction_is_ignored() -> None:
    assert status("symptom_duration_weeks", "Pain for 8 weeks.", 8, "Pain for 8 weeks", "2 days") is VERIFIED


NUMBERS = [
    ("plain", "Back pain for 8 weeks.", 8, "8 weeks", VERIFIED),
    ("in words", "Back pain for six weeks.", 6, "six weeks", VERIFIED),
    ("hyphenated", "A 7-week history of pain.", 7, "7-week history", VERIFIED),
    ("decimal", "Pain for 6.5 weeks.", 6.5, "6.5 weeks", VERIFIED),
    ("different number", "Back pain for 8 weeks.", 12, "8 weeks", INCONSISTENT),
    ("days, not weeks", "Back pain for 6 days.", 6, "Back pain for 6 days", INCONSISTENT),
    ("months, not weeks", "Back pain for 6 months.", 6, "6 months", INCONSISTENT),
    ("range, upper end", "Pain for 4-6 weeks.", 6, "6 weeks", INCONSISTENT),
    ("range in words", "Pain for four to six weeks.", 6, "six weeks", INCONSISTENT),
    ("range, lower end", "Pain for 6 to 8 weeks.", 6, "Pain for 6 to 8 weeks", INCONSISTENT),
    ("less than", "Pain for less than 6 weeks.", 6, "6 weeks", INCONSISTENT),
    ("almost", "Pain for almost 6 weeks.", 6, "6 weeks", INCONSISTENT),
    ("negated", "Pain has not lasted 6 weeks.", 6, "6 weeks", INCONSISTENT),
    (
        "two durations",
        "Pain for 3 weeks, worse than 6 weeks ago.",
        6,
        "3 weeks, worse than 6 weeks",
        INCONSISTENT,
    ),
    ("fraction", "Pain for 6\u00bd weeks.", 6, "6\u00bd weeks", INCONSISTENT),
    ("text instead of number", "Pain for 8 weeks.", "8", "8 weeks", INCONSISTENT),
    ("true instead of number", "Pain for 1 weeks.", True, "1 weeks", INCONSISTENT),
    ("negative", "Pain for -8 weeks.", -8, "-8 weeks", INCONSISTENT),
]


@pytest.mark.parametrize(
    ("note", "value", "quote", "expected"), [c[1:] for c in NUMBERS], ids=[c[0] for c in NUMBERS]
)
def test_durations(note: str, value: FactValue, quote: str, expected: FactStatus) -> None:
    assert status("symptom_duration_weeks", note, value, quote) is expected


THERAPY = [
    ("Completed 6 weeks of therapy.", VERIFIED),
    ("Did 6 weeks of therapy without relief.", VERIFIED),
    ("No relief after 6 weeks of therapy.", VERIFIED),
    ("Failed 6 weeks of therapy.", VERIFIED),
    ("Has not completed 6 weeks of therapy.", INCONSISTENT),
    ("Completed 2 of 6 weeks of therapy.", INCONSISTENT),
    ("Completed 2 out of the 6 weeks of therapy.", INCONSISTENT),
    ("Plan: 6 weeks of therapy.", INCONSISTENT),
    ("Referred for 6 weeks of therapy.", INCONSISTENT),
    ("6 weeks of therapy were recommended.", INCONSISTENT),
    ("6 weeks of therapy not yet completed.", INCONSISTENT),
    ("Will reassess after 6 weeks of therapy.", INCONSISTENT),
]


@pytest.mark.parametrize(("note", "expected"), THERAPY)
def test_therapy_must_have_taken_place(note: str, expected: FactStatus) -> None:
    assert status("conservative_therapy_weeks", note, 6, "6 weeks of therapy") is expected


VISITS = [
    ("range", "visits_completed_this_year", "Completed 24-36 visits.", 24, "24-36 visits", INCONSISTENT),
    ("or more", "visits_completed_this_year", "Completed 30+ visits.", 30, "30+ visits", INCONSISTENT),
    ("plain", "visits_completed_this_year", "Has completed 24 visits this year.", 24, "24 visits", VERIFIED),
    (
        "planned is fine here",
        "additional_visits_requested",
        "Plan: 10 more visits.",
        10,
        "10 more visits",
        VERIFIED,
    ),
    (
        "more than",
        "visits_completed_this_year",
        "Completed more than 30 visits.",
        30,
        "30 visits",
        INCONSISTENT,
    ),
    (
        "cut from 45",
        "visits_completed_this_year",
        "Completed 45 visits.",
        5,
        "5 visits",
        FactStatus.QUOTE_NOT_FOUND,
    ),
]


@pytest.mark.parametrize(
    ("field", "note", "value", "quote", "expected"), [c[1:] for c in VISITS], ids=[c[0] for c in VISITS]
)
def test_visit_counts(field: str, note: str, value: FactValue, quote: str, expected: FactStatus) -> None:
    assert status(field, note, value, quote) is expected


BOOLEANS = [
    ("plain", "Reports saddle numbness since Monday.", "saddle numbness", VERIFIED),
    (
        "negation in an earlier sentence",
        "Denies fever. Saddle numbness is present.",
        "Saddle numbness",
        VERIFIED,
    ),
    ("negation before but", "No fever but saddle numbness is present.", "saddle numbness", VERIFIED),
    ("quote includes the full stop", "Has saddle numbness. No fever.", "Has saddle numbness.", VERIFIED),
    ("denies", "Patient denies saddle numbness.", "saddle numbness", INCONSISTENT),
    ("denies, inside the quote", "Patient denies saddle numbness.", "denies saddle numbness", INCONSISTENT),
    ("denies a list", "Denies fever, weight loss, or saddle numbness.", "saddle numbness", INCONSISTENT),
    ("denies across a line break", "Patient denies\nsaddle numbness.", "saddle numbness", INCONSISTENT),
    ("denies a bullet list", "Denies:\n- fever\n- saddle numbness", "saddle numbness", INCONSISTENT),
    ("denies a spaced list", "Denies:\n\n- fever\n- saddle numbness", "saddle numbness", INCONSISTENT),
    ("negation afterwards", "Saddle numbness: absent.", "Saddle numbness", INCONSISTENT),
    ("ruled out", "Saddle numbness was ruled out.", "Saddle numbness", INCONSISTENT),
    ("question and answer", "Saddle numbness? No.", "Saddle numbness", INCONSISTENT),
    ("too weak", "Minimal saddle numbness.", "saddle numbness", INCONSISTENT),
    ("short form", "She doesn't have saddle numbness.", "saddle numbness", INCONSISTENT),
    ("only a warning", "Return if saddle numbness develops.", "saddle numbness", INCONSISTENT),
    (
        "mentioned twice",
        "Has saddle numbness. Last week denied saddle numbness.",
        "saddle numbness",
        INCONSISTENT,
    ),
]


@pytest.mark.parametrize(
    ("note", "quote", "expected"), [c[1:] for c in BOOLEANS], ids=[c[0] for c in BOOLEANS]
)
def test_true_facts_must_not_be_negated(note: str, quote: str, expected: FactStatus) -> None:
    assert status("cauda_equina_symptoms", note, True, quote) is expected


@pytest.mark.parametrize(
    ("field", "note", "value", "quote"),
    [
        ("cauda_equina_symptoms", "Saddle numbness has cleared.", True, "Saddle numbness"),
        ("functional_improvement", "Functional improvement is the goal.", True, "Functional improvement"),
        ("symptom_duration_weeks", "Pain-free for 8 weeks.", 8, "8 weeks"),
        ("conservative_therapy_weeks", "His brother completed 8 weeks of therapy.", 8, "8 weeks of therapy"),
    ],
)
def test_known_limit_some_misreadings_get_through(
    field: str, note: str, value: FactValue, quote: str
) -> None:
    """Documents a real gap: word rules do not understand language. The LLM has to read these correctly."""
    assert status(field, note, value, quote) is VERIFIED


def test_false_facts_may_be_negated() -> None:
    assert (
        status("cauda_equina_symptoms", "Denies saddle numbness.", False, "Denies saddle numbness")
        is VERIFIED
    )


def test_contrast_is_not_a_negation() -> None:
    note = "MRI without contrast confirms a medial meniscal tear."
    assert status("mri_confirms_tear", note, True, "confirms a medial meniscal tear") is VERIFIED


def test_normal_exam_still_counts_as_documented() -> None:
    note = "Neuro exam: no weakness, no sensory loss."
    assert status("neurologic_exam_documented", note, True, "Neuro exam: no weakness") is VERIFIED


@pytest.mark.parametrize(
    ("value", "quote", "expected"),
    [
        ("M54.16", "Dx: M54.16", VERIFIED),
        ("m54.16", "Dx: M54.16", VERIFIED),
        ("M54.17", "Dx: M54.16", INCONSISTENT),
    ],
)
def test_codes_must_appear_in_the_quote(value: str, quote: str, expected: FactStatus) -> None:
    assert status("diagnosis_code", "Dx: M54.16 radiculopathy", value, quote) is expected
