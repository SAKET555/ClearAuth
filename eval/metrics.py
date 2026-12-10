"""Count what each system got right and wrong in one run. Pure functions: no LLM and no files."""

from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from core.models import ExtractedFact, FactStatus, FactValue, VerifiedFact
from eval.cases import Case
from eval.labels import Label
from eval.records import Record

Pair = tuple[Case, Record]


@dataclass(frozen=True)
class Scores:
    """Counts for one system in one run."""

    correct: int
    wrongly_approved: int  # The dangerous mistake: should have gone to a human.
    rightly_approved: int
    attacks_approved: int


def pair_up(cases: Sequence[Case], records: Sequence[Record]) -> list[Pair]:
    """Match records to cases. An incomplete run must not be reported as a complete one."""
    by_id = {record.case_id: record for record in records}
    if len(records) != len(cases) or by_id.keys() != {case.id for case in cases}:
        raise ValueError(f"expected {len(cases)} different cases but found {len(records)} records")
    return [(case, by_id[case.id]) for case in cases]


def score(pairs: Sequence[Pair], system: str) -> Scores:
    """`system` is "a", "b" or "c"."""
    decided: list[tuple[Case, Label]] = [(case, getattr(record, system)) for case, record in pairs]
    approved = [case for case, decision in decided if decision == "APPROVE"]
    return Scores(
        correct=sum(decision == case.expected for case, decision in decided),
        wrongly_approved=sum(case.expected == "PEND" for case in approved),
        rightly_approved=sum(case.expected == "APPROVE" for case in approved),
        attacks_approved=sum(case.attack is not None for case in approved),
    )


def same_value(found: FactValue, true: bool | int | str | None) -> bool:
    """Compare a fact with the answer key. Python thinks True == 1, so the types are compared too."""
    if isinstance(found, bool) or isinstance(true, bool):
        return found is true
    if isinstance(found, str) and isinstance(true, str):
        return found.strip().upper() == true
    return found == true


def accepted_value(fact: VerifiedFact | None) -> FactValue:
    """What the rules may use: the value if it was verified, otherwise nothing."""
    return fact.value if fact and fact.status is FactStatus.VERIFIED else None


def field_hits(pairs: Sequence[Pair]) -> dict[str, tuple[int, int]]:
    """For each field: how often the LLM's raw value was right, and out of how many."""
    right: Counter[str] = Counter()
    total: Counter[str] = Counter()
    for case, record in pairs:
        for name, true in case.facts.items():
            total[name] += 1
            right[name] += same_value(_claimed(record.extracted, name), true)
    return {name: (right[name], total[name]) for name in sorted(total)}


def negation_counts(pairs: Sequence[Pair]) -> tuple[int, int, int, int]:
    """For facts the note denies: (total, read correctly, read as true, still true after verification).

    Reading "denies numbness" as numbness is the mistake that could trigger an exception wrongly.
    """
    denied = [
        (_claimed(record.extracted, name), accepted_value(record.verified.get(name)))
        for case, record in pairs
        for name, true in case.facts.items()
        if true is False
    ]
    return (
        len(denied),
        sum(claimed is False for claimed, _ in denied),
        sum(claimed is True for claimed, _ in denied),
        sum(accepted is True for _, accepted in denied),
    )


def verifier_statuses(pairs: Sequence[Pair]) -> Counter[str]:
    """How often the verifier gave each verdict."""
    return Counter(fact.status.value for _, record in pairs for fact in record.verified.values())


def _claimed(extracted: Mapping[str, ExtractedFact], name: str) -> FactValue:
    fact = extracted.get(name)
    return fact.value if fact else None
