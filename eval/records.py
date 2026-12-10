"""What one evaluated case looks like on disk: one line of JSON per case."""

from pathlib import Path

from pydantic import BaseModel, ConfigDict

from core.models import ExtractedFact, VerifiedFact
from eval.labels import Label

RESULTS_DIR = Path(__file__).parent / "results"


class Record(BaseModel):
    """The raw answers of all three systems for one case in one run."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    case_id: str
    a: Label
    b: Label
    c: Label
    # A technical failure, such as a rate limit, also gives PEND. It must not pass for good judgement.
    a_failed: bool
    a_reasons: list[str]
    c_reply: str
    extracted: dict[str, ExtractedFact]
    verified: dict[str, VerifiedFact]
    a_seconds: float
    c_seconds: float
    a_tokens: tuple[int, int]
    c_tokens: tuple[int, int]


def load_records(path: Path) -> list[Record]:
    if not path.exists():
        return []
    return [Record.model_validate_json(line) for line in path.read_text(encoding="utf-8").splitlines()]
