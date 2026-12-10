"""The HTTP interface: what can be asked, what is checked, and which status codes come back."""

import os
import secrets
from collections.abc import Callable
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import BaseModel, Field, StringConstraints, model_validator

from backend.store import CaseRow, NotPendingError, Status, Store
from core.ledger import ChainCheck, LedgerEntry
from core.models import ReviewAction
from core.pipeline import PipelineResult
from core.policies import LoadedPolicy

Process = Callable[[str, str], PipelineResult]  # Takes (cpt, note). Never raises.
Text = Annotated[str, StringConstraints(strip_whitespace=True)]


class NewCase(BaseModel):
    """A request for authorization."""

    cpt: str = Field(pattern=r"^\d{5}$")
    note: Text = Field(min_length=1, max_length=20_000)


class Review(BaseModel):
    """A person's decision."""

    action: ReviewAction
    reviewer: Text = Field(min_length=1, max_length=100)
    reason: Text = Field(default="", max_length=2_000)

    @model_validator(mode="after")
    def denial_needs_a_reason(self) -> "Review":
        if self.action is ReviewAction.DENY and not self.reason:
            raise ValueError("a denial needs a written reason")
        return self


class CaseSummary(BaseModel):
    """One row of the queue."""

    id: str
    cpt: str
    title: str
    status: Status
    created_at: str
    flagged: bool


class CaseDetail(CaseSummary):
    """Everything about one case."""

    note: str
    result: PipelineResult | None
    reviewer: str | None
    review_reason: str | None


class PolicyInfo(BaseModel):
    """What the dashboard needs to show a policy."""

    cpt: str
    title: str
    version: str
    sections: dict[str, str]


def check_token(x_access_token: Annotated[str, Header()] = "") -> None:
    """One shared password for the demo, if one is configured. It is not a user account system."""
    expected = os.environ.get("CLEARAUTH_ACCESS_TOKEN", "")
    # compare_digest takes equally long for every wrong guess, so timing reveals nothing.
    if expected and not secrets.compare_digest(x_access_token.encode(), expected.encode()):
        raise HTTPException(401, "missing or wrong access token")


def get_store(request: Request) -> Store:
    store: Store = request.app.state.store
    return store


def get_policies(request: Request) -> dict[str, LoadedPolicy]:
    policies: dict[str, LoadedPolicy] = request.app.state.policies
    return policies


Stored = Annotated[Store, Depends(get_store)]
Policies = Annotated[dict[str, LoadedPolicy], Depends(get_policies)]
router = APIRouter(prefix="/api", dependencies=[Depends(check_token)])


# Plain `def`, not `async def`: FastAPI then uses a worker thread, so a slow LLM does not block others.
@router.post("/cases", status_code=201)
def create_case(new: NewCase, request: Request, store: Stored, policies: Policies) -> CaseDetail:
    case_id = store.create(new.cpt, new.note)
    process: Process = request.app.state.process
    store.finish(case_id, process(new.cpt, new.note))
    return get_case(case_id, store, policies)


@router.get("/cases")
def list_cases(store: Stored, policies: Policies, status: Status | None = None) -> list[CaseSummary]:
    return [_summary(row, policies) for row in store.find(status)]


@router.get("/cases/{case_id}")
def get_case(case_id: str, store: Stored, policies: Policies) -> CaseDetail:
    row = store.get(case_id)
    if row is None:
        raise HTTPException(404, "no such case")
    return CaseDetail(
        **_summary(row, policies).model_dump(),
        note=row.note,
        result=_result(row),
        reviewer=row.reviewer,
        review_reason=row.review_reason,
    )


@router.post("/cases/{case_id}/review")
def review_case(case_id: str, review: Review, store: Stored, policies: Policies) -> CaseDetail:
    get_case(case_id, store, policies)  # 404 if it does not exist.
    try:
        store.review(case_id, review.action, review.reviewer, review.reason)
    except NotPendingError as error:
        raise HTTPException(409, "this case is not waiting for a review") from error
    return get_case(case_id, store, policies)


@router.get("/policies")
def list_policies(policies: Policies) -> list[PolicyInfo]:
    return [
        PolicyInfo(cpt=cpt, title=p.policy.title, version=p.policy.version, sections=p.sections)
        for cpt, p in policies.items()
    ]


@router.get("/ledger")
def list_ledger(store: Stored, case_id: str | None = None) -> list[LedgerEntry]:
    return store.ledger(case_id)


@router.get("/ledger/verify")
def verify_ledger(store: Stored) -> ChainCheck:
    return store.check_ledger()


def _result(row: CaseRow) -> PipelineResult | None:
    return PipelineResult.model_validate_json(row.result) if row.result else None


def _summary(row: CaseRow, policies: dict[str, LoadedPolicy]) -> CaseSummary:
    result = _result(row)
    loaded = policies.get(row.cpt)
    return CaseSummary(
        id=row.id,
        cpt=row.cpt,
        title=loaded.policy.title if loaded else "Unknown procedure",
        status=Status(row.status),
        created_at=row.created_at,
        flagged=result.scan.flagged if result else False,
    )
