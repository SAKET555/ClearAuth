"""Reading the intake agent's reply: good JSON is accepted, everything else is refused."""

import pytest

from core.intake import describe_fields, parse_facts
from tests.helpers import POLICIES

POLICY = POLICIES["72148"]
GOOD = '{"symptom_duration_weeks": {"value": 8, "quote": "for 8 weeks", "conflicting_quote": null}}'


def test_every_field_is_described() -> None:
    text = describe_fields(POLICY)
    assert all(f"- {name} (" in text for name in POLICY.fields)


@pytest.mark.parametrize("reply", [GOOD, f"```json\n{GOOD}\n```", f"\n```\n{GOOD}```  "])
def test_valid_reply(reply: str) -> None:
    assert parse_facts(POLICY, reply)["symptom_duration_weeks"].value == 8


@pytest.mark.parametrize(
    "reply",
    [
        "",
        "Error: the model is overloaded",
        "Here are the facts: " + GOOD,
        "{}",
        "[]",
        '{"decision": {"value": "APPROVE", "quote": null}}',
        '{"symptom_duration_weeks": 8}',
        '{"symptom_duration_weeks": {"value": [8], "quote": "8 weeks"}}',
        '{"symptom_duration_weeks": {"value": 8, "quote": "8 weeks", "verified": true}}',
        '{"symptom_duration_weeks": {"value": NaN, "quote": "8 weeks"}}',
        GOOD[:-1],
    ],
)
def test_invalid_reply(reply: str) -> None:
    with pytest.raises(ValueError):
        parse_facts(POLICY, reply)
