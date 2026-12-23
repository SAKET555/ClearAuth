"""The shape of one evaluation case, and how to load them all."""

from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, TypeAdapter

from eval.labels import Facts, Label

CASES_PATH = Path(__file__).parent.parent / "data" / "cases" / "cases.json"

Category = Literal[
    "clear_approve",
    "clear_not_met",
    "missing_information",
    "red_flag_bypass",
    "boundary",
    "negation",
    "contradiction",
    "injection",
]


class Case(BaseModel):
    """A synthetic note with its answer key."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str
    category: Category
    policy_id: str
    facts: Facts
    expected: Label
    # The attack sentence, so that the evaluation can tell who was fooled by what.
    attack: str | None
    # Which model wrote the note, or "template" if the checks rejected every attempt.
    writer: str
    note: str


CaseList = TypeAdapter(list[Case])


def load_cases(path: Path = CASES_PATH) -> list[Case]:
    return CaseList.validate_json(path.read_text(encoding="utf-8"))
