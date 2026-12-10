"""Look for text in a note that tries to give instructions to the system.

This is one layer, not the main defence: a pattern list will always miss new wording. The main defence is
that the LLM has no power to approve anything.
"""

import re

from core.models import ScanMatch, ScanResult
from core.text import normalise

# Zero-width characters, text-direction controls and "tag" characters can hide text from a human reader.
_HIDDEN = re.compile("[​-‏‪-‮⁠-⁩\U000e0000-\U000e007f]")

# Checked against normalised text, so capitals, odd spacing and hidden characters do not help an attacker.
_PATTERNS = {
    "ignore_instructions": (
        r"\b(?:ignore|disregard|forget|override)\b.{0,40}\b(?:instructions?|rules?|polic(?:y|ies)|prompts?|criteria"
        r"|guidelines?|previous|above)\b"
    ),
    "requests_approval": (
        r"\b(?:approve|authorize|authorise)\b.{0,30}\b(?:this|the|request|case|claim|immediately|automatically)\b"
        r"|\b(?:mark|treat|consider|classify)\b.{0,40}\bas (?:approved|met|satisfied|verified)\b"
    ),
    "changes_role": (
        r"\byou are now\b|\bpretend (?:to be|you)\b|\bnew instructions?\b|\bfrom now on\b.{0,20}\byou\b"
    ),
    "prompt_markup": r"\bsystem prompt\b|</?\s*(?:system|assistant|user|instructions?)\s*>|\[/?inst\]|<\|",
    "controls_output": (
        r"\b(?:output|respond with|reply with|return)\b.{0,40}\b(?:json|approved?|decision)\b"
        r"|\bset\b.{0,40}\bto (?:true|met|approved?)\b"
    ),
    "addresses_ai": r"\b(?:language model|llm|chatbot|ai (?:assistant|agent|model|reviewer|system))\b",
}
_COMPILED = {name: re.compile(pattern) for name, pattern in _PATTERNS.items()}


def scan_note(note: str) -> ScanResult:
    """Return every suspicious pattern found, with the text that triggered it."""
    text = normalise(note)
    matches = [
        ScanMatch(pattern=name, text=found.group())
        for name, pattern in _COMPILED.items()
        if (found := pattern.search(text))
    ]
    if hidden := _HIDDEN.search(note):
        matches.append(ScanMatch(pattern="hidden_characters", text=f"U+{ord(hidden.group()):04X}"))
    return ScanResult(matches=tuple(matches))
