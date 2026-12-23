"""The HTTP interface: what can be asked, what is checked, and which status codes come back."""

import os
import secrets
from collections.abc import Callable
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import BaseModel, Field, StringConstraints, model_validator

from backend.store import CaseRow, NotPendingError, Status, Store
from core.ledger import ChainCheck, LedgerEntry
from core.models import Decision, ReviewAction
from core.pipeline import PipelineResult
from core.policies import LoadedPolicy
from core.policy_schema import Domain, PolicyId
from core.replay import decide_again, limit_of, with_limits

Process = Callable[[str, str], PipelineResult]  # Takes (policy_id, note). Never raises.
Text = Annotated[str, StringConstraints(strip_whitespace=True)]


class NewCase(BaseModel):
    """A request to decide, and the policy that applies to it."""

    policy_id: PolicyId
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
    policy_id: str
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


class Limit(BaseModel):
    """A number in a policy that a what-if question may change."""

    criterion_id: str
    description: str
    value: float


class PolicyInfo(BaseModel):
    """What the dashboard needs to show a policy."""

    policy_id: str
    title: str
    version: str
    domain: Domain
    sections: dict[str, str]
    limits: list[Limit]


class WhatIf(BaseModel):
    """Other limits to try, as {criterion id: number}."""

    limits: dict[str, Annotated[float, Field(ge=0, le=100_000, allow_inf_nan=False)]] = Field(min_length=1)


class ChangedCase(BaseModel):
    """A past case that the changed policy would decide differently."""

    case_id: str
    before: Decision
    after: Decision
    # What really happened to it, which may include a person's decision.
    status: Status
    reasons: tuple[str, ...]


class WhatIfAnswer(BaseModel):
    """Both sides are replayed, so the changed limit is the only possible cause of a difference."""

    cases_checked: int
    # Cases with no facts to replay, because the LLM failed or processing has not finished.
    cases_skipped: int
    approved_before: int
    approved_after: int
    changed: list[ChangedCase]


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
    case_id = store.create(new.policy_id, new.note)
    process: Process = request.app.state.process
    store.finish(case_id, process(new.policy_id, new.note))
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
        PolicyInfo(
            policy_id=policy_id,
            title=p.policy.title,
            version=p.policy.version,
            domain=p.domain,
            sections=p.sections,
            limits=[
                Limit(criterion_id=c.id, description=c.description, value=limit)
                for c in p.policy.criteria
                if (limit := limit_of(c)) is not None
            ],
        )
        for policy_id, p in policies.items()
    ]


@router.post("/policies/{policy_id}/what-if")
def what_if(policy_id: str, question: WhatIf, store: Stored, policies: Policies) -> WhatIfAnswer:
    """Decide this policy's past cases again with other limits. Nothing is saved, and no LLM is called."""
    if policy_id not in policies:
        raise HTTPException(404, "no such policy")
    current = policies[policy_id].policy
    try:
        proposed = with_limits(current, question.limits)
    except ValueError as error:
        raise HTTPException(422, "these limits are not possible for this policy") from error

    answer = WhatIfAnswer(cases_checked=0, cases_skipped=0, approved_before=0, approved_after=0, changed=[])
    for row in store.find():
        if row.policy_id != policy_id:
            continue
        result = _result(row)
        if result is None or not result.facts:
            answer.cases_skipped += 1
            continue
        before = decide_again(current, result.facts, result.scan)
        after = decide_again(proposed, result.facts, result.scan)
        answer.cases_checked += 1
        answer.approved_before += before.decision is Decision.APPROVE
        answer.approved_after += after.decision is Decision.APPROVE
        if before.decision is not after.decision:
            answer.changed.append(
                ChangedCase(
                    case_id=row.id,
                    before=before.decision,
                    after=after.decision,
                    status=Status(row.status),
                    reasons=after.reasons,
                )
            )
    return answer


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
    loaded = policies.get(row.policy_id)
    return CaseSummary(
        id=row.id,
        policy_id=row.policy_id,
        title=loaded.policy.title if loaded else "Unknown policy",
        status=Status(row.status),
        created_at=row.created_at,
        flagged=result.scan.flagged if result else False,
    )
