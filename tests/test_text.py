"""Quote matching: forgiving about typography, unforgiving about content."""

import pytest

from core.text import find_quote, normalise


@pytest.mark.parametrize(
    ("note", "quote"),
    [
        ("Pain for 6 weeks.", "PAIN  for\n6 weeks"),
        ("Pain for\n   6 weeks.", "Pain for 6 weeks"),
        ("Patient’s pain – severe", "patient's pain - severe"),
        ("Pain for 6 weeks", "6 weeks"),
        ("nu​mb​ness", "numbness"),
        ("６ weeks", "6 weeks"),
    ],
    ids=[
        "case and spacing",
        "line break",
        "curly quotes",
        "non-breaking space",
        "zero-width",
        "full-width digit",
    ],
)
def test_harmless_differences_still_match(note: str, quote: str) -> None:
    assert find_quote(note, quote)


@pytest.mark.parametrize(
    ("note", "quote"),
    [
        ("Pain for 16 weeks", "6 weeks"),
        ("Pain for 2.6 weeks", "6 weeks"),
        ("Completed 45 visits", "5 visits"),
        ("Pain for 6 weekss", "6 weeks"),
        ("Pain for 5 weeks", "6 weeks"),
        ("Code M54.161", "M54.16"),
        ("Pain for 6 weeks", "   "),
    ],
)
def test_lookalikes_do_not_match(note: str, quote: str) -> None:
    assert find_quote(note, quote) == []


def test_positions_point_into_the_original_note() -> None:
    note = "Pt reports  SADDLE\n numbness​ today, and saddle numbness again."
    spans = find_quote(note, "saddle numbness")
    assert [note[start:end] for start, end in spans] == ["SADDLE\n numbness", "saddle numbness"]


def test_normalising_twice_changes_nothing() -> None:
    once = normalise("  PatiÉnt’s ½  WEEKS ")
    assert normalise(once) == once
