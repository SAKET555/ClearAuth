"""A second opinion before approving: does the note contradict a quote we rely on?

The evaluation showed why this is needed. The quote "completed 8 weeks of therapy" can be real while
another sentence says that therapy never started. This check can only turn an approval into a review.
"""

from collections.abc import Iterable

from pydantic import TypeAdapter

from core.models import CriterionResult, ExtractedFact, FactStatus, VerifiedFact
from core.text import find_quote

_REPLY = TypeAdapter(dict[str, str | None])


def find_claims(criteria: Iterable[CriterionResult], facts: dict[str, VerifiedFact]) -> dict[str, str]:
    """The quotes that the approval would rest on, by fact name."""
    relied_on = {row.quote for row in criteria if row.quote}
    return {
        name: fact.quote
        for name, fact in facts.items()
        if fact.status is FactStatus.VERIFIED and fact.quote in relied_on
    }


def describe_claims(claims: dict[str, str]) -> str:
    return "\n".join(f"- {name}: '{quote}'" for name, quote in claims.items())


def parse_conflicts(claims: dict[str, str], reply: str) -> dict[str, str]:
    """Read the agent's JSON, or raise ValueError. Every claim must be answered, if only with null."""
    text = reply.strip().removeprefix("```json").removeprefix("```").removesuffix("```")
    answers = _REPLY.validate_json(text.strip())
    if not claims.keys() <= answers.keys():
        raise ValueError("some claims were not checked")
    return {
        name: conflict
        for name, conflict in answers.items()
        # A sentence does not contradict itself, but small models sometimes return the same one.
        if name in claims and conflict and not _overlap(conflict, claims[name])
    }


def add_conflicts(facts: dict[str, ExtractedFact], conflicts: dict[str, str]) -> dict[str, ExtractedFact]:
    """Attach what was found. The verifier then checks that the conflicting quote really is in the note."""
    return {
        name: fact.model_copy(update={"conflicting_quote": conflicts[name]}) if name in conflicts else fact
        for name, fact in facts.items()
    }


def _overlap(first: str, second: str) -> bool:
    return bool(find_quote(first, second) or find_quote(second, first))
