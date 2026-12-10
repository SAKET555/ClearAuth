"""The audit ledger: any change to history is detected, and the known limits are written down as tests."""

from typing import Any

import pytest

from core.ledger import EventType, LedgerEntry, canonical_json, compute_hash, next_entry, verify_chain


def build_chain(length: int = 4) -> list[LedgerEntry]:
    chain: list[LedgerEntry] = []
    for number in range(length):
        chain.append(
            next_entry(
                chain[-1] if chain else None,
                case_id="case-1",
                event_type=EventType.DECISION,
                timestamp=f"2026-01-01T00:00:0{number}Z",
                actor="system",
                payload={"decision": "PEND", "step": number},
            )
        )
    return chain


def changed(entry: LedgerEntry, **changes: Any) -> LedgerEntry:
    return entry.model_copy(update=changes)


def test_untouched_chain_is_valid() -> None:
    check = verify_chain(build_chain())
    assert (check.valid, check.entries_checked, check.problem) == (True, 4, None)


def test_empty_ledger_is_valid() -> None:
    assert verify_chain([]).valid


@pytest.mark.parametrize(
    "changes",
    [
        {"payload": {"decision": "APPROVE", "step": 1}},
        {"case_id": "case-2"},
        {"actor": "someone else"},
        {"timestamp": "2020-01-01T00:00:00Z"},
        {"event_type": EventType.HUMAN_REVIEW},
        {"seq": 9},
        {"prev_hash": "f" * 64},
        {"hash": "f" * 64},
    ],
    ids=lambda changes: next(iter(changes)),
)
def test_changing_any_field_is_detected(changes: dict[str, Any]) -> None:
    chain = build_chain()
    chain[1] = changed(chain[1], **changes)
    check = verify_chain(chain)
    assert not check.valid
    assert check.entries_checked == 1


def test_recomputing_one_hash_after_a_change_is_still_detected() -> None:
    """A smarter attacker fixes the hash of the entry they changed. The next entry gives them away."""
    chain = build_chain()
    forged = changed(chain[1], payload={"decision": "APPROVE"})
    chain[1] = changed(forged, hash=compute_hash(forged))
    assert verify_chain(chain).problem == "entry 3 does not link to the entry before it"


def test_removing_an_entry_is_detected() -> None:
    chain = build_chain()
    assert not verify_chain(chain[:1] + chain[2:]).valid
    assert not verify_chain(chain[1:]).valid


def test_gap_in_the_numbering_is_detected() -> None:
    """The newest entry has no successor to expose it, so its number needs its own check."""
    chain = build_chain()
    renumbered = changed(chain[-1], seq=9)
    chain[-1] = changed(renumbered, hash=compute_hash(renumbered))
    assert verify_chain(chain).problem == "expected entry 4 but found entry 9"


def test_reordering_is_detected() -> None:
    first, second, third, fourth = build_chain()
    assert not verify_chain([first, third, second, fourth]).valid


def test_known_limit_removing_the_newest_entries_is_not_detected() -> None:
    """Why we say tamper-evident and not tamper-proof."""
    assert verify_chain(build_chain()[:-1]).valid


def test_entry_survives_being_stored_as_text() -> None:
    chain = [LedgerEntry.model_validate_json(entry.model_dump_json()) for entry in build_chain()]
    assert verify_chain(chain).valid


def test_canonical_json_ignores_key_order_and_rejects_nan() -> None:
    assert (
        canonical_json({"b": 1, "a": [1.5, "é"]})
        == canonical_json({"a": [1.5, "é"], "b": 1})
        == '{"a":[1.5,"é"],"b":1}'
    )
    with pytest.raises(ValueError, match="Out of range"):
        canonical_json({"a": float("nan")})
