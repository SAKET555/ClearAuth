"""Process one case: the fixed pipeline plus the real LLM agents, within a time budget.

Python calls the pipeline directly. No LLM chooses whether or when a step runs, so there is no
"the coordinator skipped its tool" failure to guard against.
"""

import asyncio
import uuid
from collections.abc import Mapping
from dataclasses import dataclass

from langchain_core.language_models import BaseChatModel

from core.pipeline import PipelineResult, failed_result, run_pipeline
from core.policies import LoadedPolicy
from llm.agents import Agents, chat_model, configured_model

CASE_TIME_LIMIT_SECONDS = 90


@dataclass(frozen=True)
class CaseRun:
    """The result of one case, with the tokens the provider reported."""

    result: PipelineResult
    input_tokens: int = 0
    output_tokens: int = 0


def run_case(
    policy_id: str,
    note: str,
    policies: Mapping[str, LoadedPolicy],
    chat: BaseChatModel | None = None,
    time_limit_seconds: float = CASE_TIME_LIMIT_SECONDS,
) -> CaseRun:
    """Process one case. This never raises: every failure becomes a PEND result.

    `chat` lets tests pass a pretend model. Otherwise the model comes from the environment.
    """
    run_id = str(uuid.uuid4())
    provider, model = configured_model()
    try:
        agents = Agents(chat or chat_model(provider, model))
    except Exception as error:
        return CaseRun(failed_result(run_id, f"the LLM could not be set up ({type(error).__name__})"))
    pipeline = run_pipeline(
        run_id=run_id, policy_id=policy_id, note=note, policies=policies, call_agent=agents, model=model
    )
    try:
        # Called from a worker thread or a script, never from inside a running event loop.
        result = asyncio.run(asyncio.wait_for(pipeline, time_limit_seconds))
    except TimeoutError:
        result = failed_result(run_id, "the case took longer than the time limit")
    return CaseRun(result, agents.input_tokens, agents.output_tokens)
