"""The decision gate: APPROVE needs everything to be right, and DENY does not exist."""

from itertools import product

import pytest

from core.gate import decide
from core.models import Decision, Outcome, ReviewAction, ScanMatch, ScanResult
from tests.helpers import result

CLEAN = ScanResult()
FLAGGED = ScanResult(matches=(ScanMatch(pattern="ignore_instructions", text="ignore previous rules"),))


def test_the_machine_has_no_word_for_deny() -> None:
    assert {decision.value for decision in Decision} == {"APPROVE", "PEND"}
    assert "DENY" in {action.value for action in ReviewAction}


@pytest.mark.parametrize("count", [0, 1, 2, 3, 4])
def test_every_combination_of_inputs(count: int) -> None:
    """Exhaustive: APPROVE happens only with at least one criterion, all met, a clean scan and no errors."""
    for outcomes in product(Outcome, repeat=count):
        for scan, errors in product([CLEAN, FLAGGED], [(), ("timeout",)]):
            gate = decide([result(outcome) for outcome in outcomes], scan, errors)
            perfect = count > 0 and set(outcomes) == {Outcome.MET} and not scan.flagged and not errors
            assert gate.decision is (Decision.APPROVE if perfect else Decision.PEND)
            assert bool(gate.reasons) is not perfect, "PEND must always explain itself"


def test_reasons_tell_the_reviewer_what_to_look_at() -> None:
    reasons = " | ".join(
        decide([result(Outcome.MISSING), result(Outcome.NOT_MET)], FLAGGED, ["timeout"]).reasons
    )
    for expected in (
        "possible injection: ignore_instructions",
        "missing: A rule (§2.1)",
        "not met:",
        "timeout",
    ):
        assert expected in reasons
