"""The API with a real database and a pretend pipeline."""

from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

from backend.app import create_app
from backend.store import Status, Store
from core.ledger import EventType
from core.models import Decision
from core.pipeline import AuditEvent, PipelineResult, failed_result

APPROVE = PipelineResult(
    run_id="r",
    decision=Decision.APPROVE,
    reasons=(),
    events=(AuditEvent(event_type=EventType.DECISION, actor="gate", payload={"decision": "APPROVE"}),),
)
REVIEW = {"action": "APPROVE", "reviewer": "Sam"}


def process(policy_id: str, note: str) -> PipelineResult:
    """Approves only notes that say so, which lets each test choose the outcome."""
    return APPROVE if "good" in note else failed_result("r", "test")


@pytest.fixture
def url(tmp_path: Path) -> str:
    return f"sqlite:///{(tmp_path / 'test.db').as_posix()}"


@pytest.fixture
def client(url: str) -> Iterator[TestClient]:
    with TestClient(create_app(database_url=url, process=process)) as client:
        yield client


def submit(client: TestClient, note: str = "unclear note") -> str:
    response = client.post("/api/cases", json={"policy_id": "72148", "note": note})
    assert response.status_code == 201
    return str(response.json()["id"])


def tamper(url: str, sql: str) -> None:
    """Change the database behind the application's back."""
    with create_engine(url).begin() as connection:
        connection.execute(text(sql))


def test_machine_approves_or_hands_over(client: TestClient) -> None:
    good, unclear = submit(client, "good note"), submit(client)
    assert client.get(f"/api/cases/{good}").json()["status"] == "AUTO_APPROVED"
    assert client.get(f"/api/cases/{unclear}").json()["status"] == "PENDING_REVIEW"
    queue = client.get("/api/cases", params={"status": "PENDING_REVIEW"}).json()
    assert [case["id"] for case in queue] == [unclear]
    assert len(client.get("/api/cases").json()) == 2


@pytest.mark.parametrize(
    "body",
    [
        {"policy_id": "NOT an id", "note": "x"},
        {"policy_id": "72148", "note": "  "},
        {"policy_id": "72148", "note": "x" * 20_001},
        {},
    ],
)
def test_invalid_case_is_refused(client: TestClient, body: dict[str, str]) -> None:
    assert client.post("/api/cases", json=body).status_code == 422


def test_unknown_case(client: TestClient) -> None:
    assert client.get("/api/cases/nope").status_code == 404
    assert client.post("/api/cases/nope/review", json=REVIEW).status_code == 404


def test_denial_needs_a_reason(client: TestClient) -> None:
    case_id = submit(client)
    denial = {"action": "DENY", "reviewer": "Sam", "reason": " "}
    assert client.post(f"/api/cases/{case_id}/review", json=denial).status_code == 422
    response = client.post(f"/api/cases/{case_id}/review", json=denial | {"reason": "Not covered"})
    assert (response.status_code, response.json()["status"]) == (200, "HUMAN_DENIED")


def test_a_case_is_reviewed_only_once(client: TestClient) -> None:
    case_id = submit(client)
    assert client.post(f"/api/cases/{case_id}/review", json=REVIEW).status_code == 200
    assert client.post(f"/api/cases/{case_id}/review", json=REVIEW).status_code == 409
    approved = submit(client, "good note")
    assert client.post(f"/api/cases/{approved}/review", json=REVIEW).status_code == 409


def test_every_step_is_in_the_ledger(client: TestClient) -> None:
    case_id = submit(client)
    client.post(f"/api/cases/{case_id}/review", json=REVIEW)
    entries = client.get("/api/ledger", params={"case_id": case_id}).json()
    assert [entry["event_type"] for entry in entries] == ["CASE_RECEIVED", "DECISION", "HUMAN_REVIEW"]
    assert entries[-1]["actor"] == "reviewer:Sam"
    assert "unclear note" not in str(entries)
    assert client.get("/api/ledger/verify").json() == {"valid": True, "entries_checked": 3, "problem": None}


def test_tampering_is_reported_but_the_server_stays_alive(client: TestClient, url: str) -> None:
    submit(client)
    assert client.get("/api/ready").status_code == 200
    tamper(url, "UPDATE ledger SET actor = 'nobody' WHERE seq = 1")
    assert client.get("/api/ready").status_code == 503
    assert client.get("/api/ledger/verify").json()["valid"] is False
    assert client.get("/api/health").status_code == 200


def test_cases_at_the_same_time_keep_the_chain_intact(client: TestClient) -> None:
    with ThreadPoolExecutor(8) as pool:
        ids = set(pool.map(lambda _: submit(client), range(24)))
    assert len(ids) == 24
    assert client.get("/api/ledger/verify").json()["entries_checked"] == 48
    assert client.get("/api/ready").status_code == 200


def test_two_reviewers_at_the_same_time(client: TestClient) -> None:
    case_id = submit(client)
    with ThreadPoolExecutor(6) as pool:
        codes = list(
            pool.map(lambda _: client.post(f"/api/cases/{case_id}/review", json=REVIEW).status_code, range(6))
        )
    assert sorted(codes) == [200, 409, 409, 409, 409, 409]


def test_interrupted_case_is_handed_to_a_person_after_a_restart(url: str) -> None:
    store = Store(url)
    store.prepare()
    old, recent = store.create("72148", "old"), store.create("72148", "recent")
    tamper(url, f"UPDATE cases SET created_at = '2020-01-01T00:00:00.000+00:00' WHERE id = '{old}'")
    store.prepare()
    statuses = {row.id: row.status for row in store.find()}
    # The recent one may still be running on another server.
    assert statuses == {old: Status.PENDING_REVIEW, recent: Status.PROCESSING}
    assert store.check_ledger().valid


def test_access_token(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CLEARAUTH_ACCESS_TOKEN", "secret")
    assert client.get("/api/cases").status_code == 401
    assert client.get("/api/cases", headers={"X-Access-Token": "wrong"}).status_code == 401
    assert client.get("/api/cases", headers={"X-Access-Token": "secret"}).status_code == 200
    assert client.get("/api/health").status_code == 200


def test_policies_include_their_sections(client: TestClient) -> None:
    policies = {policy["policy_id"]: policy for policy in client.get("/api/policies").json()}
    assert "6 weeks" in policies["72148"]["sections"]["2.1"]
