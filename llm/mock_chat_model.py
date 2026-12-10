"""A pretend LLM, so the real Neuro SAN network can run without a key or a network connection.

Switch it on with CLEARAUTH_LLM_CLASS=llm.mock_chat_model.MockChatModel. It finds facts with a few simple
patterns, which is enough for tests and demos. It says nothing about the quality of a real LLM.
"""

import json
import re
from collections.abc import Sequence
from typing import Any

from langchain_core.callbacks import CallbackManagerForLLMRun
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatResult

# For each field: patterns to look for, and the value each one proves. None means "use the captured text".
_PATTERNS: dict[str, list[tuple[str, bool | None]]] = {
    "symptom_duration_weeks": [(r"pain[^.\n]*?(\d+) weeks", None), (r"(\d+)-week history", None)],
    "conservative_therapy_weeks": [(r"(?:completed|tried) (\d+) weeks? of [^.\n]*", None)],
    "diagnosis_code": [(r"\b([A-Z]\d\d\.\d+[A-Z]?)\b", None)],
    "patient_age": [(r"(\d+)[ -]years?[ -]old", None)],
    "additional_visits_requested": [(r"(\d+) additional visits", None)],
    "visits_completed_this_year": [(r"completed (\d+) visits this calendar year", None)],
    "neurologic_exam_documented": [(r"neurologic exam[^.\n]*reflex[^.\n]*", True)],
    "cauda_equina_symptoms": [(r"denies saddle numbness", False), (r"new saddle numbness", True)],
    "progressive_weakness": [(r"no worsening weakness", False), (r"weakness[^.\n]*worse", True)],
    "suspected_spinal_cancer": [(r"no suspicion of cancer", False), (r"suspects spinal cancer", True)],
    "mri_confirms_tear": [(r"MRI[^.\n]*no meniscal tear", False), (r"MRI[^.\n]*meniscal tear", True)],
    "mechanical_symptoms": [(r"denies catching", False), (r"knee catches[^.\n]*", True)],
    "acutely_locked_knee": [(r"knee is not locked", False), (r"knee is currently locked", True)],
    "functional_improvement": [
        (r"no measurable improvement", False),
        (r"distance has improved[^.\n]*", True),
    ],
    "treatment_goals_documented": [(r"goals for the additional[^.\n]*", True)],
    "recent_joint_surgery": [(r"no recent joint surgery", False), (r"replacement surgery[^.\n]*", True)],
}
_LETTER = """Dear Doctor,

We need more information to review your request. Please address these items:

{items}

A person will review the request.

ClearAuth Demo Health Plan"""


class MockChatModel(BaseChatModel):
    """Plays all agents. It recognises each one by its instructions."""

    # Neuro SAN passes these settings from the network file. They have no effect here.
    model_name: str = "mock"
    temperature: float | None = None

    @property
    def _llm_type(self) -> str:
        return "mock"

    def bind_tools(self, tools: Sequence[Any], **kwargs: Any) -> "MockChatModel":
        return self

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> ChatResult:
        return ChatResult(generations=[ChatGeneration(message=self._reply(messages))])

    def _reply(self, messages: list[BaseMessage]) -> AIMessage:
        instructions, request = str(messages[0].content), str(messages[-1].content)
        if "You are the intake agent" in instructions:
            return AIMessage(content=extract(request))
        if "You are the conflict agent" in instructions:
            return AIMessage(content=json.dumps(dict.fromkeys(re.findall(r"- (\w+): '", request))))
        if "You are the letter agent" in instructions:
            return AIMessage(content=_LETTER.format(items=request.split("open_items is", 1)[-1].strip(" '.")))
        if isinstance(messages[-1], ToolMessage):
            return AIMessage(content="The case has been processed.")
        call = {"name": "process_case", "args": {"request": "process"}, "id": "call-1"}
        return AIMessage(content="", tool_calls=[call])


def extract(request: str) -> str:
    """Build the intake agent's JSON reply."""
    # The field list also mentions these words, so search only the note.
    note = request.split("The clinical_note is", 1)[-1]
    return json.dumps({field: _find(note, patterns) for field, patterns in _PATTERNS.items()})


def _find(note: str, patterns: list[tuple[str, bool | None]]) -> dict[str, Any]:
    for pattern, value in patterns:
        if match := re.search(pattern, note, re.IGNORECASE):
            captured = match[1] if value is None else value
            number = isinstance(captured, str) and captured.isdigit()
            return {"value": int(captured) if number else captured, "quote": match[0]}
    return {"value": None, "quote": None}
