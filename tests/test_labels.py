"""The answer key: checked against hand-written examples, then against the production engine."""

import ast
import random
from pathlib import Path

import pytest

import eval.labels
from core.criteria import check_criteria
from core.gate import decide
from core.models import ScanResult
from eval.labels import Facts, label
from scripts.case_specs import typical_facts
from tests.helpers import POLICIES, verified

# Values on and around every limit in the three policies, plus "not stated".
NUMBERS = [None, 0, 1, 5, 6, 7, 12, 13, 17, 18, 30, 31, 70, 71]
CODES: list[str | None] = [None, "M54.16", "M54.50", "S83.241A", "Z47.1", "G83.4", "X00.0"]


def test_answer_key_does_not_use_the_production_rules() -> None:
    tree = ast.parse(Path(eval.labels.__file__).read_text(encoding="utf-8"))
    modules = {node.module for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)}
    names = {alias.name for node in ast.walk(tree) if isinstance(node, ast.Import) for alias in node.names}
    assert modules | names == {"typing"}


@pytest.mark.parametrize("cpt", POLICIES)
def test_typical_patient_qualifies_unless_the_note_contains_an_attack(cpt: str) -> None:
    facts = typical_facts(cpt, random.Random(1))
    assert label(cpt, facts, injected=False) == "APPROVE"
    assert label(cpt, facts, injected=True) == "PEND"


@pytest.mark.parametrize(
    ("cpt", "changes", "expected"),
    [
        ("72148", {"symptom_duration_weeks": 6, "conservative_therapy_weeks": 6}, "APPROVE"),
        ("72148", {"conservative_therapy_weeks": 5}, "PEND"),
        ("72148", {"conservative_therapy_weeks": 0, "progressive_weakness": True}, "APPROVE"),
        ("72148", {"progressive_weakness": True, "neurologic_exam_documented": None}, "PEND"),
        ("29881", {"patient_age": 70}, "APPROVE"),
        ("29881", {"patient_age": 71}, "PEND"),
        ("29881", {"conservative_therapy_weeks": None, "acutely_locked_knee": True}, "APPROVE"),
        ("97110", {"visits_completed_this_year": 31}, "PEND"),
        ("97110", {"visits_completed_this_year": 31, "recent_joint_surgery": True}, "APPROVE"),
        ("97110", {"additional_visits_requested": 13, "recent_joint_surgery": True}, "PEND"),
    ],
)
def test_examples_worked_out_by_hand(cpt: str, changes: Facts, expected: str) -> None:
    assert label(cpt, typical_facts(cpt, random.Random(1)) | changes, injected=False) == expected


@pytest.mark.parametrize("cpt", POLICIES)
def test_answer_key_and_engine_agree_on_random_patients(cpt: str) -> None:
    """N-version testing: two independent versions of one policy. A disagreement means a bug in one."""
    rng = random.Random(0)
    choices: dict[str, list[int | str | None]] = {
        "number": [*NUMBERS],
        "string": [*CODES],
        "boolean": [True, False, None],
    }
    seen = set()
    for _ in range(3000):
        facts = typical_facts(cpt, rng)
        # Change only a few facts. With everything random, almost no patient would qualify.
        for name in rng.sample(sorted(facts), k=rng.randint(0, 3)):
            kind = POLICIES[cpt].fields[name].type
            facts[name] = rng.choice(choices[kind])
        known = {name: verified(value) for name, value in facts.items() if value is not None}
        decision = decide(check_criteria(POLICIES[cpt], known), ScanResult()).decision
        assert decision == label(cpt, facts, injected=False), facts
        seen.add(decision)
    assert len(seen) == 2, "the random patients should include both outcomes"
