"""A tamper-evident audit log: each entry contains the hash of the one before it.

Changing, inserting, reordering or removing an entry breaks the chain from that point on. It is not
tamper-PROOF: someone able to rewrite the whole table could rebuild every hash, and deleting the newest
entries leaves a shorter chain that is still valid. Detecting that needs a copy of the latest hash
stored somewhere else.

This module does not store anything or read the clock, so its results depend only on its inputs.
"""

import hashlib
import json
from collections.abc import Iterable
from enum import StrEnum

from pydantic import JsonValue

from core.models import Model

GENESIS_HASH = "0" * 64  # What the first entry points to.


class EventType(StrEnum):
    """Every step that is audited."""

    CASE_RECEIVED = "CASE_RECEIVED"
    INJECTION_SCAN = "INJECTION_SCAN"
    FACTS_EXTRACTED = "FACTS_EXTRACTED"
    FACTS_VERIFIED = "FACTS_VERIFIED"
    CRITERIA_CHECKED = "CRITERIA_CHECKED"
    CONFLICT_CHECK = "CONFLICT_CHECK"
    DECISION = "DECISION"
    HUMAN_REVIEW = "HUMAN_REVIEW"


class LedgerEntry(Model):
    """One audited step."""

    seq: int
    case_id: str
    event_type: EventType
    timestamp: str  # ISO 8601 text. Databases may change a datetime's precision, which would change the hash.
    actor: str
    payload: dict[str, JsonValue]
    prev_hash: str
    hash: str


class ChainCheck(Model):
    """Result of verifying the ledger."""

    valid: bool
    entries_checked: int
    problem: str | None = None


def canonical_json(data: JsonValue) -> str:
    """Canonical JSON: one fixed spelling for the same data, so the same data always has the same hash."""
    return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def next_entry(
    previous: LedgerEntry | None,
    *,
    case_id: str,
    event_type: EventType,
    timestamp: str,
    actor: str,
    payload: dict[str, JsonValue],
) -> LedgerEntry:
    """Create the entry that follows `previous`, or the first one if `previous` is None."""
    unhashed = LedgerEntry(
        seq=previous.seq + 1 if previous else 1,
        case_id=case_id,
        event_type=event_type,
        timestamp=timestamp,
        actor=actor,
        payload=payload,
        prev_hash=previous.hash if previous else GENESIS_HASH,
        hash="",
    )
    return unhashed.model_copy(update={"hash": compute_hash(unhashed)})


def compute_hash(entry: LedgerEntry) -> str:
    """Hash everything in the entry except the hash itself."""
    content = entry.model_dump(mode="json", exclude={"hash"})
    return hashlib.sha256(canonical_json(content).encode("utf-8")).hexdigest()


def verify_chain(entries: Iterable[LedgerEntry]) -> ChainCheck:
    """Recompute every hash and stop at the first entry that does not fit."""
    expected_seq, expected_prev = 1, GENESIS_HASH
    for entry in entries:
        problem = None
        if entry.seq != expected_seq:
            problem = f"expected entry {expected_seq} but found entry {entry.seq}"
        elif entry.prev_hash != expected_prev:
            problem = f"entry {entry.seq} does not link to the entry before it"
        elif entry.hash != compute_hash(entry):
            problem = f"the content of entry {entry.seq} does not match its hash"
        if problem:
            return ChainCheck(valid=False, entries_checked=expected_seq - 1, problem=problem)
        expected_seq, expected_prev = entry.seq + 1, entry.hash
    return ChainCheck(valid=True, entries_checked=expected_seq - 1)
