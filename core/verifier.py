"""Evidence or it didn't happen: accept a fact only if the note really contains it."""

from core.consistency import supports
from core.models import ExtractedFact, FactStatus, VerifiedFact
from core.policy_schema import FieldSpec, Policy
from core.text import find_quote, normalise, split_sentence

# Shorter quotes, such as "6" or "no", would match by accident and tell a reviewer nothing.
MIN_QUOTE_LENGTH = 3


def verify_facts(policy: Policy, note: str, extracted: dict[str, ExtractedFact]) -> dict[str, VerifiedFact]:
    """Check every field the policy asks for. Extra fields invented by the LLM are dropped."""
    return {
        name: _verify(spec, note, extracted.get(name, ExtractedFact()))
        for name, spec in policy.fields.items()
    }


def _verify(spec: FieldSpec, note: str, fact: ExtractedFact) -> VerifiedFact:
    if fact.value is None or fact.quote is None:
        return _result(fact, FactStatus.ABSENT)

    spans = find_quote(note, fact.quote) if len(normalise(fact.quote)) >= MIN_QUOTE_LENGTH else []
    if not spans:
        return _result(fact, FactStatus.QUOTE_NOT_FOUND)

    # The LLM may report a contradiction. This can only make the system more cautious, never less.
    if fact.conflicting_quote and find_quote(note, fact.conflicting_quote):
        return _result(fact, FactStatus.CONFLICTING, spans[0])

    # If the quote appears several times, we cannot know which one was meant, so all must agree.
    if not all(supports(fact.value, spec, split_sentence(note, span)) for span in spans):
        return _result(fact, FactStatus.INCONSISTENT, spans[0])
    return _result(fact, FactStatus.VERIFIED, spans[0])


def _result(fact: ExtractedFact, status: FactStatus, span: tuple[int, int] | None = None) -> VerifiedFact:
    return VerifiedFact(value=fact.value, quote=fact.quote, status=status, note_span=span)
