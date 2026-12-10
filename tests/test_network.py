"""The real Neuro SAN network with a pretend LLM: the result arrives, and every failure ends in PEND."""

import time
from collections.abc import Iterator
from typing import Any

import pytest

from backend import neuro_san_adapter
from backend.neuro_san_adapter import read_result, run_case
from core.ledger import EventType
from core.models import Decision
from core.pipeline import failed_result
from eval.cases import load_cases

CASES = {case.id: case for case in load_cases()}
CLEAR = CASES["case-004"]


@pytest.fixture(autouse=True)
def use_mock(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    use_llm(monkeypatch, "llm.mock_chat_model.MockChatModel")
    yield
    neuro_san_adapter._factory.cache_clear()


def use_llm(monkeypatch: pytest.MonkeyPatch, name: str) -> None:
    monkeypatch.setenv("CLEARAUTH_LLM_CLASS", name)
    monkeypatch.setenv("CLEARAUTH_LLM_MODEL", "mock")
    # The network file, including these settings, is read once and then remembered.
    neuro_san_adapter._factory.cache_clear()


def test_clear_case_is_approved() -> None:
    assert run_case(CLEAR.cpt, CLEAR.note).result.decision is Decision.APPROVE


def test_incomplete_case_gets_a_letter() -> None:
    case = CASES["case-021"]
    result = run_case(case.cpt, case.note).result
    assert result.decision is Decision.PEND
    assert result.letter and "conservative therapy" in result.letter


@pytest.mark.parametrize("name", ["SkipsTheTool", "ProviderFails"])
def test_misbehaving_llm_means_pend(name: str, monkeypatch: pytest.MonkeyPatch) -> None:
    use_llm(monkeypatch, f"tests.misbehaving_llms.{name}")
    assert run_case(CLEAR.cpt, CLEAR.note).result.decision is Decision.PEND


def test_second_tool_call_is_ignored(monkeypatch: pytest.MonkeyPatch) -> None:
    use_llm(monkeypatch, "tests.misbehaving_llms.CallsTheToolTwice")
    result = run_case(CLEAR.cpt, CLEAR.note).result
    assert result.decision is Decision.APPROVE
    assert [event.event_type for event in result.events].count(EventType.DECISION) == 1


def test_time_limit_means_pend(monkeypatch: pytest.MonkeyPatch) -> None:
    use_llm(monkeypatch, "tests.misbehaving_llms.Hangs")
    started = time.monotonic()
    assert run_case(CLEAR.cpt, CLEAR.note, time_limit_seconds=2).result.decision is Decision.PEND
    assert time.monotonic() - started < 5


APPROVAL_OF_ANOTHER_RUN = failed_result("someone-else", "x").model_dump(mode="json") | {"decision": "APPROVE"}


@pytest.mark.parametrize(
    "message",
    [
        {},
        {"text": "APPROVED"},
        {"sly_data": {"result": APPROVAL_OF_ANOTHER_RUN}},
        {"sly_data": {"result": {"run_id": "my-run", "decision": "APPROVE"}}},
        {"sly_data": {"result": "APPROVE"}},
    ],
    ids=["nothing", "chat text", "another run", "incomplete", "not a result"],
)
def test_result_that_cannot_be_trusted_is_refused(message: dict[str, Any]) -> None:
    assert read_result("my-run", [message]).decision is Decision.PEND
