"""What-if questions: the right decisions change, impossible questions are refused, nothing is saved."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.app import POLICY_DIR, create_app
from backend.processing import run_case
from core.models import Decision, ScanMatch, ScanResult
from core.pipeline import PipelineResult
from core.policies import load_policies
from core.replay import decide_again, limit_of, with_limits
from llm.mock_chat_model import MockChatModel
from scripts.load_demo import ACCESS_REQUEST, demo_requests
from tests.helpers import POLICIES, verified

ACCESS = POLICIES["production-db-read"]
LOADED = load_policies(POLICY_DIR)
FACTS = {
    "system_name": verified("orders-db"),
    "read_only": verified(True),
    "access_days": verified(20),
    "manager_approved": verified(True),
    "security_training_completed": verified(True),
    "ticket_documented": verified(True),
}


@pytest.mark.parametrize(
    ("limit", "expected"), [(30, Decision.APPROVE), (20, Decision.APPROVE), (19, Decision.PEND)]
)
def test_changed_limit_changes_the_decision(limit: float, expected: Decision) -> None:
    assert decide_again(with_limits(ACCESS, {"time_limit": limit}), FACTS, ScanResult()).decision is expected
    assert next(limit_of(c) for c in ACCESS.criteria if c.id == "time_limit") == 30, (
        "the original is unchanged"
    )


def test_reason_shows_the_limit_that_was_tried() -> None:
    reasons = decide_again(with_limits(ACCESS, {"time_limit": 14}), FACTS, ScanResult()).reasons
    assert "(what if: 14)" in reasons[0]


def test_no_limit_can_approve_a_suspicious_note() -> None:
    scan = ScanResult(matches=(ScanMatch(pattern="p", text="t"),))
    assert decide_again(with_limits(ACCESS, {"time_limit": 9999}), FACTS, scan).decision is Decision.PEND


@pytest.mark.parametrize(
    "limits", [{"nope": 5}, {"manager_approval": 0}, {"time_limit": -1}, {"time_limit": 2.5}]
)
def test_impossible_changes_are_refused(limits: dict[str, float]) -> None:
    with pytest.raises(ValueError):
        with_limits(ACCESS, limits)


@pytest.mark.parametrize(("policy_id", "note"), demo_requests())
def test_replay_without_a_change_repeats_every_decision(policy_id: str, note: str) -> None:
    result = run_case(policy_id, note, LOADED, MockChatModel()).result
    again = decide_again(with_limits(POLICIES[policy_id], {}), result.facts, result.scan)
    assert (again.decision, again.reasons) == (result.decision, result.reasons)


def process(policy_id: str, note: str) -> PipelineResult:
    return run_case(policy_id, note, LOADED, MockChatModel()).result


@pytest.fixture
def client(tmp_path: Path) -> Iterator[TestClient]:
    url = f"sqlite:///{(tmp_path / 'test.db').as_posix()}"
    with TestClient(create_app(database_url=url, process=process)) as client:
        yield client


def submit(client: TestClient, days: int) -> str:
    note = ACCESS_REQUEST.format(system="orders-db", days=days, ticket=1)
    return str(client.post("/api/cases", json={"policy_id": ACCESS.id, "note": note}).json()["id"])


def ask(client: TestClient, limits: dict[str, object], policy_id: str = ACCESS.id) -> dict[str, object]:
    response = client.post(f"/api/policies/{policy_id}/what-if", json={"limits": limits})
    return {"code": response.status_code, **response.json()}


def test_what_if_reports_changes_and_saves_nothing(client: TestClient) -> None:
    _, long, too_long = submit(client, 10), submit(client, 20), submit(client, 45)
    denial = {"action": "DENY", "reviewer": "Sam", "reason": "Too long"}
    client.post(f"/api/cases/{too_long}/review", json=denial)
    before = (client.get("/api/cases").json(), client.get("/api/ledger").json())

    stricter = ask(client, {"time_limit": 14})
    assert (stricter["cases_checked"], stricter["approved_before"], stricter["approved_after"]) == (3, 2, 1)
    assert [(c["case_id"], c["after"]) for c in stricter["changed"]] == [(long, "PEND")]  # type: ignore[attr-defined]

    looser = ask(client, {"time_limit": 60})
    # The new rule would approve something that a person has denied. That is worth knowing before changing it.
    assert [(c["case_id"], c["after"], c["status"]) for c in looser["changed"]] == [  # type: ignore[attr-defined]
        (too_long, "APPROVE", "HUMAN_DENIED")
    ]
    assert (client.get("/api/cases").json(), client.get("/api/ledger").json()) == before


def test_bad_questions_get_clear_errors(client: TestClient) -> None:
    assert ask(client, {"nope": 1})["code"] == 422
    assert ask(client, {"time_limit": -1})["code"] == 422
    assert ask(client, {"time_limit": "many"})["code"] == 422
    assert ask(client, {"time_limit": 1}, "no-such-policy")["code"] == 404


def test_cases_without_facts_are_skipped(client: TestClient) -> None:
    client.app.state.process = lambda policy_id, note: process("no-such-policy", note)  # type: ignore[attr-defined]
    submit(client, 5)
    answer = ask(client, {"time_limit": 14})
    assert (answer["cases_checked"], answer["cases_skipped"]) == (0, 1)
