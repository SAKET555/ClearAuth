"""The real agent runner with pretend LLMs: the result arrives, and every failure ends in PEND."""

import time

import pytest
from langchain_core.language_models import BaseChatModel

from backend.app import POLICY_DIR
from backend.processing import run_case
from core.models import Decision
from core.policies import load_policies
from eval.cases import load_cases
from llm.agents import format_request
from llm.mock_chat_model import MockChatModel
from tests.misbehaving_llms import ClaimsApproval, FailsOnce, Hangs, ProviderFails

POLICIES = load_policies(POLICY_DIR)
CASES = {case.id: case for case in load_cases()}
CLEAR = CASES["case-004"]


def decide(chat: BaseChatModel, time_limit_seconds: float = 90) -> Decision:
    return run_case(CLEAR.cpt, CLEAR.note, POLICIES, chat, time_limit_seconds).result.decision


def test_clear_case_is_approved() -> None:
    assert decide(MockChatModel()) is Decision.APPROVE


def test_incomplete_case_gets_a_letter() -> None:
    case = CASES["case-021"]
    result = run_case(case.cpt, case.note, POLICIES, MockChatModel()).result
    assert result.decision is Decision.PEND
    assert result.letter and "conservative therapy" in result.letter


@pytest.mark.parametrize("chat", [ClaimsApproval(), ProviderFails()], ids=["claims approval", "fails"])
def test_misbehaving_llm_means_pend(chat: BaseChatModel) -> None:
    assert decide(chat) is Decision.PEND


def test_one_provider_failure_is_retried() -> None:
    assert decide(FailsOnce()) is Decision.APPROVE


def test_time_limit_means_pend() -> None:
    started = time.monotonic()
    assert decide(Hangs(), time_limit_seconds=2) is Decision.PEND
    assert time.monotonic() - started < 5


def test_unknown_provider_means_pend(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CLEARAUTH_LLM", "no-such-provider")
    assert run_case(CLEAR.cpt, CLEAR.note, POLICIES).result.decision is Decision.PEND


def test_mock_provider_is_chosen_by_the_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CLEARAUTH_LLM", "mock")
    assert run_case(CLEAR.cpt, CLEAR.note, POLICIES).result.decision is Decision.APPROVE


def test_each_argument_gets_its_own_tags() -> None:
    assert format_request({"fields": "a", "clinical_note": "b"}) == (
        "<fields>\na\n</fields>\n\n<clinical_note>\nb\n</clinical_note>"
    )
