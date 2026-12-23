"""Cases and the audit ledger in one database, changed together.

Every method that changes something writes the case and its ledger entries in ONE transaction. There can
be no decision without its audit trail, and no audit entry for something that did not happen.
"""

import hashlib
import json
import uuid
from collections.abc import Callable, Iterable, Sequence
from datetime import UTC, datetime, timedelta
from enum import StrEnum

from sqlalchemy import Text, create_engine, func, select, update
from sqlalchemy.engine import CursorResult
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column

from core.ledger import ChainCheck, EventType, LedgerEntry, canonical_json, next_entry, verify_chain
from core.models import Decision, ReviewAction
from core.pipeline import AuditEvent, PipelineResult, failed_result


class Status(StrEnum):
    """Where a case is. The machine can never set HUMAN_DENIED; only `review` does."""

    PROCESSING = "PROCESSING"
    AUTO_APPROVED = "AUTO_APPROVED"
    PENDING_REVIEW = "PENDING_REVIEW"
    HUMAN_APPROVED = "HUMAN_APPROVED"
    HUMAN_DENIED = "HUMAN_DENIED"


class NotPendingError(Exception):
    """The case is not waiting for a review, perhaps because someone else was faster."""


class Base(DeclarativeBase):
    """Base of all tables."""


class CaseRow(Base):
    """One request. `result` is the pipeline's full answer as JSON text."""

    __tablename__ = "cases"

    id: Mapped[str] = mapped_column(primary_key=True)
    policy_id: Mapped[str]
    note: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(index=True)
    created_at: Mapped[str]
    result: Mapped[str | None] = mapped_column(Text)
    reviewer: Mapped[str | None]
    review_reason: Mapped[str | None] = mapped_column(Text)


class LedgerRow(Base):
    """One audit entry. The payload is text because a JSON column may reorder keys and break the hash."""

    __tablename__ = "ledger"

    seq: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    case_id: Mapped[str] = mapped_column(index=True)
    event_type: Mapped[str]
    timestamp: Mapped[str]
    actor: Mapped[str]
    payload: Mapped[str] = mapped_column(Text)
    prev_hash: Mapped[str]
    hash: Mapped[str]


class Store:
    """All database access."""

    def __init__(self, url: str) -> None:
        self._engine = create_engine(url)

    def prepare(self) -> None:
        """Create missing tables, and hand over cases that a crash left unfinished."""
        Base.metadata.create_all(self._engine)
        # Only old ones: with several servers, another one may still be working on a recent case.
        limit = (datetime.now(UTC) - timedelta(minutes=5)).isoformat()
        with Session(self._engine) as session:
            query = select(CaseRow.id).where(CaseRow.status == Status.PROCESSING, CaseRow.created_at < limit)
            stuck = session.scalars(query).all()
        for case_id in stuck:
            self.finish(case_id, failed_result(case_id, "processing was interrupted"))

    def create(self, policy_id: str, note: str) -> str:
        """Save the case before any LLM runs, so that a crash can never make it disappear."""
        case_id = uuid.uuid4().hex[:12]
        received = AuditEvent(
            event_type=EventType.CASE_RECEIVED,
            actor="api",
            # A fingerprint proves later which note was judged, without copying it into the log.
            payload={"policy_id": policy_id, "note_sha256": hashlib.sha256(note.encode()).hexdigest()},
        )

        def change(session: Session) -> None:
            row = CaseRow(
                id=case_id, policy_id=policy_id, note=note, status=Status.PROCESSING, created_at=_now()
            )
            session.add(row)
            _append(session, case_id, [received])

        self._commit(change)
        return case_id

    def finish(self, case_id: str, result: PipelineResult) -> None:
        """Save the machine's answer."""
        approved = result.decision is Decision.APPROVE
        status = Status.AUTO_APPROVED if approved else Status.PENDING_REVIEW

        def change(session: Session) -> None:
            _move(session, case_id, Status.PROCESSING, status=status, result=result.model_dump_json())
            _append(session, case_id, result.events)

        self._commit(change)

    def review(self, case_id: str, action: ReviewAction, reviewer: str, reason: str) -> None:
        """Save a person's decision, or raise NotPendingError."""
        approved = action is ReviewAction.APPROVE
        status = Status.HUMAN_APPROVED if approved else Status.HUMAN_DENIED
        event = AuditEvent(
            event_type=EventType.HUMAN_REVIEW,
            actor=f"reviewer:{reviewer}",
            payload={"action": action.value, "reason": reason},
        )

        def change(session: Session) -> None:
            _move(
                session,
                case_id,
                Status.PENDING_REVIEW,
                status=status,
                reviewer=reviewer,
                review_reason=reason,
            )
            _append(session, case_id, [event])

        self._commit(change)

    def get(self, case_id: str) -> CaseRow | None:
        with Session(self._engine) as session:
            return session.get(CaseRow, case_id)

    def find(self, status: Status | None = None) -> Sequence[CaseRow]:
        """Newest first."""
        query = select(CaseRow).order_by(CaseRow.created_at.desc())
        with Session(self._engine) as session:
            return session.scalars(query.where(CaseRow.status == status) if status else query).all()

    def ledger(self, case_id: str | None = None) -> list[LedgerEntry]:
        query = select(LedgerRow).order_by(LedgerRow.seq)
        with Session(self._engine) as session:
            rows = session.scalars(query.where(LedgerRow.case_id == case_id) if case_id else query)
            return [_to_entry(row) for row in rows]

    def check_ledger(self) -> ChainCheck:
        return verify_chain(self.ledger())

    def _commit(self, change: Callable[[Session], None]) -> None:
        """Run one transaction.

        Optimistic concurrency: two requests may pick the same next `seq`. The primary key lets only one
        of them win, and the other starts again from the new end of the chain.
        """
        for attempt in range(5):
            try:
                with Session(self._engine) as session, session.begin():
                    change(session)
                return
            except (IntegrityError, OperationalError):
                if attempt == 4:
                    raise


def _move(session: Session, case_id: str, expected: Status, **values: str) -> None:
    """Change a case only if it still has the expected status, checked by the database in the same step."""
    query = update(CaseRow).where(CaseRow.id == case_id, CaseRow.status == expected).values(**values)
    outcome = session.execute(query)
    if not isinstance(outcome, CursorResult) or outcome.rowcount != 1:
        raise NotPendingError(case_id)


def _append(session: Session, case_id: str, events: Iterable[AuditEvent]) -> None:
    """Link new events to the end of the chain."""
    last = session.scalar(
        select(LedgerRow).where(LedgerRow.seq == select(func.max(LedgerRow.seq)).scalar_subquery())
    )
    previous = _to_entry(last) if last else None
    for event in events:
        previous = next_entry(
            previous,
            case_id=case_id,
            event_type=event.event_type,
            timestamp=_now(),
            actor=event.actor,
            payload=event.payload,
        )
        session.add(
            LedgerRow(**previous.model_dump(exclude={"payload"}), payload=canonical_json(previous.payload))
        )


def _to_entry(row: LedgerRow) -> LedgerEntry:
    return LedgerEntry(
        seq=row.seq,
        case_id=row.case_id,
        event_type=EventType(row.event_type),
        timestamp=row.timestamp,
        actor=row.actor,
        payload=json.loads(row.payload),
        prev_hash=row.prev_hash,
        hash=row.hash,
    )


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds")
