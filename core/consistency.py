"""Does a quote support the value the LLM took from it?

A quote can be real and still be misread: "patient denies numbness" contains "numbness". These rules are
heuristics. They are written to err towards a human: a wrong alarm costs a reviewer a few minutes, while
a missed misreading could cause a wrong approval.

They are a backstop, not a guarantee. They only matter when the LLM has already misread the note, and
many phrasings still get past them (see section 12 of docs/ARCHITECTURE.md).
"""

import re

from core.models import FactValue
from core.policy_schema import FieldSpec
from core.text import contains_whole, normalise

_WORDS = (
    *("zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"),
    *("eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen"),
    "twenty",
)
_NUMBER_WORDS = {word: float(number) for number, word in enumerate(_WORDS)}
_ANY_NUMBER = rf"(?:\d+(?:\.\d+)?|{'|'.join(sorted(_WORDS, key=len, reverse=True))})"
# The surrounding rules skip parts of dates (06/12), scores (7/10) and longer numbers (1,200).
_NUMBER = re.compile(rf"(?<![\w.,/]){_ANY_NUMBER}(?!\w|[.,/]\d)")
_UNITS = {
    "weeks": re.compile(r"[\s-]*(?:\w+ )?(?:weeks?|wks?)\b"),
    # No word in between: "30 business days" is longer than 30 days.
    "days": re.compile(r"[\s-]*days?\b"),
}

# "4-6 weeks", "2 of 6 weeks", "more than 30 visits": the true number is not the one written.
_INEXACT_BEFORE = re.compile(
    r"(?:\b(?:less|fewer|more|greater) than|\b(?:under|over|almost|nearly|up to|at least|at most|not quite)"
    rf"|[<>~]|{_ANY_NUMBER}\s*(?:-|/|\b(?:to|or|of|out of)\b)(?: the| a)?)\s*$"
)
_INEXACT_AFTER = re.compile(rf"^\s*(?:\+|(?:-|\bto\b|\bor\b)\s*{_ANY_NUMBER})")

_NEGATED_NUMBER = re.compile(r"\b(?:not|never|denie[sd]|declined|refused|if|unless)\b|n't\b")

# An allow-list: therapy counts only with a sign that it happened. A list of words for "planned" would
# always be incomplete (referred, advised, enrolled, ...), and every gap in it would fail open.
_COMPLETED = re.compile(
    r"\b(?:completed|finished|did|done|underwent|attended|received|tried|failed|after|following|despite"
    r"|past|last|without|no (?:relief|improvement|benefit))\b"
)
_NOT_COMPLETED = re.compile(
    r"\b(?:will|should|must|to be|if|until|once|yet|incomplete)\b|\bnot (?:\w+ )?(?:completed|done)\b"
)

# The same idea for yes/no facts, such as "the manager has approved this".
_HAPPENED = re.compile(
    r"\b(?:completed|finished|passed|done|received|obtained|approved|signed off|granted)\b"
)
_STILL_OPEN = re.compile(
    r"\b(?:pending|awaiting|waiting|requested|scheduled|planned|expected|expects?|soon|tomorrow|next|when"
    r"|before|being|partly|partially|almost|expired)\b"
)

_NEGATED_FACT = re.compile(
    r"\b(?:no|not|never|none|nor|neither|without|deny|denies|denied|denying|neg|negative for|absent"
    r"|absence of|ruled? out|r/o|unlikely|resolved|lacks?|family history"
    r"|previously)\b|(?<!ca)n't\b|\(-\)|:\s*n\b"
    # Not really there: too weak, or only a possibility.
    r"|\b(?:minimal|little|fail(?:s|ed|ure)? to|low (?:suspicion|concern|risk)|risk of|if|unless)\b"
    # Advice about what to look out for.
    r"|\b(?:monitor|watch|warning|counsell?ed|educated|precautions)\b"
)
# Phrases that contain a negation word but do not negate anything.
_HARMLESS = re.compile(r"\bwithout (?:iv )?contrast\b|\bnot only\b")


def supports(value: FactValue, spec: FieldSpec, sentence: tuple[str, str, str]) -> bool:
    """True if the value has the right type and the quoted sentence really states it."""
    match spec.type:
        case "boolean":
            return isinstance(value, bool) and _supports_boolean(value, spec, sentence)
        case "number":
            # In Python, True is also an int, so it has to be excluded by name.
            if isinstance(value, bool) or not isinstance(value, int | float):
                return False
            return _supports_number(value, spec, sentence)
        case "string":
            return isinstance(value, str) and contains_whole(sentence[1], normalise(value))


def _supports_boolean(value: bool, spec: FieldSpec, sentence: tuple[str, str, str]) -> bool:
    # A wrong "false" can only send the case to a human, so it needs no further check.
    if not value:
        return True
    text = _HARMLESS.sub(" ", " ".join(sentence))
    if spec.must_be_completed and (
        not _HAPPENED.search(text) or _NOT_COMPLETED.search(text) or _STILL_OPEN.search(text)
    ):
        return False
    return not spec.check_negation or _NEGATED_FACT.search(text) is None


def _supports_number(value: float, spec: FieldSpec, sentence: tuple[str, str, str]) -> bool:
    before, quote, after = sentence
    if spec.must_be_completed:
        full_sentence = " ".join(sentence)
        if not _COMPLETED.search(full_sentence) or _NOT_COMPLETED.search(full_sentence):
            return False
    unit = _UNITS[spec.unit] if spec.unit else None
    candidates = [m for m in _NUMBER.finditer(quote) if unit is None or unit.match(quote, m.end())]
    # "3 weeks done of the 6 weeks advised": with two different durations, code cannot tell which is meant.
    if unit and len({_to_number(m.group()) for m in candidates}) > 1:
        return False
    matching = [m for m in candidates if _to_number(m.group()) == value]
    if not matching:
        return False
    return all(
        _is_plain_statement(f"{before} {quote[: m.start()]}", f"{quote[m.end() :]} {after}") for m in matching
    )


def _is_plain_statement(before: str, after: str) -> bool:
    """True if the number is exact and not negated."""
    inexact = _INEXACT_BEFORE.search(before) or _INEXACT_AFTER.search(after)
    return not inexact and not _NEGATED_NUMBER.search(before)


def _to_number(text: str) -> float:
    return _NUMBER_WORDS[text] if text in _NUMBER_WORDS else float(text)
