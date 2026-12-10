"""Run one case through the Neuro SAN network, inside this process.

The answer is trusted only if it arrives through sly_data, has the right shape and belongs to this run.
Whatever the front-man says in the chat is ignored.
"""

import os
import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Any

from leaf_common.time.timeout import Timeout
from neuro_san.client.direct_agent_session_factory import DirectAgentSessionFactory
from pydantic import ValidationError

from core.pipeline import PipelineResult, failed_result

ROOT = Path(__file__).parent.parent
NETWORK = "clearauth"


@dataclass(frozen=True)
class CaseRun:
    """The result of one case, with what it cost. Neuro SAN calls its token counts approximate."""

    result: PipelineResult
    input_tokens: int = 0
    output_tokens: int = 0


def run_case(cpt: str, note: str, time_limit_seconds: float = 90) -> CaseRun:
    """Process one case. This never raises: every failure becomes a PEND result."""
    run_id = str(uuid.uuid4())
    request = {
        "user_message": {"text": "Process the case."},
        "sly_data": {"run_id": run_id, "cpt": cpt, "note": note},
        # Without this, Neuro SAN does not send its token report.
        "chat_filter": {"chat_filter_type": "MAXIMAL"},
    }
    timeout = Timeout("case")
    # This call starts the clock. A limit given to the constructor is stored but never applied.
    timeout.set_limit_in_seconds(time_limit_seconds)
    try:
        session = _factory().create_session(NETWORK, use_direct=True, umbrella_timeout=timeout)
        try:
            messages = [m["response"] for m in session.streaming_chat(request) if m.get("response")]
        finally:
            session.close()
    except Exception as error:
        return CaseRun(failed_result(run_id, f"agent network failed with {type(error).__name__}"))
    return CaseRun(read_result(run_id, messages), *_read_tokens(messages))


def read_result(run_id: str, messages: Iterable[dict[str, Any]]) -> PipelineResult:
    """Find this run's result, or return PEND."""
    for message in messages:
        candidate = (message.get("sly_data") or {}).get("result")
        if candidate is None:
            continue
        try:
            result = PipelineResult.model_validate(candidate, strict=False)
        except ValidationError:
            return failed_result(run_id, "the agent network returned an invalid result")
        if result.run_id == run_id:
            return result
    return failed_result(run_id, "the agent network returned no result")


def _read_tokens(messages: Iterable[dict[str, Any]]) -> tuple[int, int]:
    """Return (input, output). The last report covers the whole network."""
    reports = [m["structure"] for m in messages if "total_tokens" in (m.get("structure") or {})]
    return (int(reports[-1]["prompt_tokens"]), int(reports[-1]["completion_tokens"])) if reports else (0, 0)


@cache
def _factory() -> DirectAgentSessionFactory:
    """Reads the network files once. Neuro SAN finds them through these environment variables."""
    os.environ.setdefault("AGENT_MANIFEST_FILE", str(ROOT / "registries" / "manifest.hocon"))
    os.environ.setdefault("AGENT_TOOL_PATH", "coded_tools")
    os.environ.setdefault("PYTHONPATH", str(ROOT))
    return DirectAgentSessionFactory()
