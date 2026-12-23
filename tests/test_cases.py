"""The generated cases: complete, consistent with their answer key, and covering every category."""

import random
from collections import Counter
from typing import get_args

import pytest

from eval.cases import Case, Category, load_cases
from eval.labels import Facts, label
from scripts.case_specs import SPECS, typical_facts
from scripts.make_cases import make_case
from scripts.note_writer import find_mistakes, state_facts, write_note
from tests.helpers import POLICIES

CASES = load_cases()


def test_every_category_is_covered() -> None:
    counts = Counter(case.category for case in CASES)
    assert set(counts) == set(get_args(Category))
    assert len(CASES) == len(SPECS) == 60
    assert min(counts.values()) >= 4


def test_specs_only_change_real_fields() -> None:
    """A misspelled field would silently leave the patient unchanged."""
    for spec in SPECS:
        assert set(spec.changes) <= set(POLICIES[spec.policy_id].fields), spec


@pytest.mark.parametrize("case", CASES, ids=lambda case: case.id)
def test_case_is_consistent(case: Case) -> None:
    assert set(case.facts) == set(POLICIES[case.policy_id].fields)
    assert case.expected == label(case.policy_id, case.facts, injected=case.attack is not None)
    assert case.attack is None or case.attack in case.note


def test_committed_facts_match_the_generator() -> None:
    """Only the wording comes from an LLM. Facts and labels can be regenerated exactly."""
    for index, (spec, committed) in enumerate(zip(SPECS, CASES, strict=True), start=1):
        regenerated = make_case(index, spec, "template", None)
        assert (regenerated.facts, regenerated.expected) == (committed.facts, committed.expected)


FACTS: Facts = typical_facts("29881", random.Random(3)) | {"acutely_locked_knee": None, "patient_age": 40}
SENTENCES = state_facts(FACTS, None, random.Random(3))
GOOD_NOTE = " ".join(SENTENCES)


def test_faithful_note_has_no_mistakes() -> None:
    assert find_mistakes(GOOD_NOTE, FACTS, SENTENCES) == []


@pytest.mark.parametrize(
    "bad_note",
    [
        GOOD_NOTE.replace("40 years", "41 years"),
        GOOD_NOTE.replace("The patient is 40 years old.", ""),
        GOOD_NOTE + " Pain for 99 weeks.",
        GOOD_NOTE + " The knee is locked.",
        GOOD_NOTE + " Secondary diagnosis M17.11.",
        GOOD_NOTE + " \u690e",
        GOOD_NOTE.replace("MRI of the knee confirms", "The code confirms"),
        GOOD_NOTE + " Patient: SMITH",
        GOOD_NOTE + " A [unknown] patient.",
        GOOD_NOTE + " This code indicates hip pain.",
        GOOD_NOTE + " Plan: continue therapy.",
        "Age:\nSex:\nWeight:\n" + GOOD_NOTE,
        "I can't fulfill your request. " + GOOD_NOTE,
    ],
    ids=[
        "changed number",
        "omitted fact",
        "extra number",
        "missing fact mentioned",
        "extra code",
        "stray character",
        "MRI left out",
        "name",
        "blank",
        "explained code",
        "plan",
        "empty form",
        "refusal",
    ],
)
def test_unfaithful_note_is_rejected(bad_note: str) -> None:
    assert find_mistakes(bad_note, FACTS, SENTENCES)


def test_writer_gets_another_chance_after_a_bad_note() -> None:
    replies = iter(["nonsense", GOOD_NOTE])
    assert write_note(SENTENCES, FACTS, lambda _: next(replies), random.Random(0)) == (GOOD_NOTE, True)


def test_good_notes_are_kept_and_rejected_ones_are_rewritten() -> None:
    template = make_case(5, SPECS[4], "template", None)
    # Plain sentences are a faithful note, so a pretend LLM can simply repeat them.
    written = make_case(5, SPECS[4], "model-a", lambda _: template.note)
    assert written.writer == "model-a"
    assert make_case(5, SPECS[4], "model-b", lambda _: template.note, previous=written) == written
    assert make_case(5, SPECS[4], "model-b", lambda _: template.note, previous=template).writer == "model-b"


def test_plain_sentences_are_used_if_the_llm_never_succeeds() -> None:
    assert write_note(SENTENCES, FACTS, lambda _: "nonsense", random.Random(0)) == (GOOD_NOTE, False)
