"""Comparing text from a note with text from an LLM, ignoring only harmless differences.

Matching is exact after normalising. Fuzzy matching is avoided on purpose: "6 weeks" and "5 weeks" are
almost the same string and completely different evidence.
"""

import re
import unicodedata

# Word processors replace plain punctuation with these. LLMs often change them back when quoting.
_PLAIN_PUNCTUATION = str.maketrans(
    {
        "\N{LEFT SINGLE QUOTATION MARK}": "'",
        "\N{RIGHT SINGLE QUOTATION MARK}": "'",
        "\N{LEFT DOUBLE QUOTATION MARK}": '"',
        "\N{RIGHT DOUBLE QUOTATION MARK}": '"',
        "\N{EN DASH}": "-",
        "\N{EM DASH}": "-",
        "\N{FRACTION SLASH}": "/",
    }
)

# Where the meaning of a sentence stops. A single line break is NOT a boundary, because text is often
# wrapped in the middle of "patient denies / numbness". Nor is a blank line after "Denies:", nor a question
# mark, because the answer follows it: "Numbness? No."
_SENTENCE_BREAK = re.compile(r"[.!]\s+(?=[A-Z])|(?<![:*])\n\s*\n|\b(?i:but|however)\b")


def normalise(text: str) -> str:
    """Lower-case, simplify spacing and punctuation, and drop invisible characters."""
    return _normalise_with_positions(text)[0]


def _normalise_with_positions(text: str) -> tuple[str, list[int]]:
    """Also return, for each output character, its position in the original text."""
    characters: list[str] = []
    positions: list[int] = []
    for position, character in enumerate(text):
        if unicodedata.category(character) == "Cf":  # invisible formatting, e.g. zero-width space
            continue
        # NFKC turns look-alike forms such as full-width letters into ordinary ones.
        for plain in unicodedata.normalize("NFKC", character).translate(_PLAIN_PUNCTUATION).casefold():
            if plain.isspace():
                if not characters or characters[-1] == " ":
                    continue
                plain = " "
            characters.append(plain)
            positions.append(position)
    if characters and characters[-1] == " ":
        characters.pop()
        positions.pop()
    return "".join(characters), positions


def contains_whole(text: str, value: str) -> bool:
    """True if `value` appears in `text` as a complete word or number."""
    return _whole(value).search(text) is not None


def find_quote(note: str, quote: str) -> list[tuple[int, int]]:
    """Return the (start, end) position in the original note of every occurrence of the quote."""
    wanted = normalise(quote)
    if not wanted:
        return []  # An empty string is "found" everywhere.
    text, positions = _normalise_with_positions(note)
    return [(positions[m.start()], positions[m.end() - 1] + 1) for m in _whole(wanted).finditer(text)]


def _whole(value: str) -> re.Pattern[str]:
    """Match complete words and numbers only: "6 weeks" must not match inside "16 weeks" or "2.6 weeks"."""
    before = r"(?<!\w)(?<!\d[.,/])" if value[:1].isalnum() else ""
    after = r"(?!\w)(?![.,/]\d)" if value[-1:].isalnum() else ""
    return re.compile(before + re.escape(value) + after)


def split_sentence(note: str, span: tuple[int, int]) -> tuple[str, str, str]:
    """Return (text before, quoted text, text after) within the sentence around a quote, normalised."""
    start, end = span
    breaks = list(_SENTENCE_BREAK.finditer(note))
    sentence_start = max((b.end() for b in breaks if b.end() <= start), default=0)
    # ">= end - 1" because a quote may include its own full stop, which is where the break begins.
    sentence_end = min((max(b.start(), end) for b in breaks if b.start() >= end - 1), default=len(note))
    return (
        normalise(note[sentence_start:start]),
        normalise(note[start:end]),
        normalise(note[end:sentence_end]),
    )
