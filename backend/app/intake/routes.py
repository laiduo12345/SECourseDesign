from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Header, Query, Request, Response
from pydantic.json_schema import SkipJsonSchema

from ..community.shared import Key, identifier
from ..drafts.models import Version
from ..errors import Rejected
from ..harvest.jobs import RunResult, manual, retry
from ..http import csrf_header, errors, session_cookie
from ..identity.guards import require_member
from ..identity.models import Identifier
from . import review
from .batch import batch_decide
from .completion import complete_candidate
from .models import (
    BatchDecisionResult,
    BatchDecisions,
    BatchResult,
    Candidate,
    CandidateEdit,
    CandidatesPage,
    IntakeDecision,
    Receipt,
    ReceiptsPage,
    Recommendation,
    SeedBatch,
)
from .records import list_own, read
from .service import accept_input

router = APIRouter(prefix="/api/v1", dependencies=[Depends(session_cookie)])

CandidateStatus = Literal["pending", "published", "linked", "returned", "merged"]


@router.post(
    "/sources/{sourceId}/runs",
    operation_id="harvest",
    status_code=202,
    responses=errors(401, 403, 404, 409),
    openapi_extra={"parameters": [csrf_header]},
)
def harvest(sourceId: Identifier, request: Request, response: Response, key: Key) -> RunResult:
    response.headers["Cache-Control"] = "no-store"
    return manual(request, identifier(sourceId), key)


@router.post(
    "/harvest-runs/{runId}/retry",
    operation_id="retryHarvest",
    status_code=202,
    responses=errors(401, 403, 404, 409),
    openapi_extra={"parameters": [csrf_header]},
)
def retry_harvest(runId: Identifier, request: Request, response: Response, key: Key) -> RunResult:
    response.headers["Cache-Control"] = "no-store"
    return retry(request, identifier(runId), key)


@router.post(
    "/seed-imports",
    operation_id="seeds",
    response_model=BatchResult,
    response_model_exclude_none=True,
    responses=errors(401, 403, 404, 409, 503),
    openapi_extra={"parameters": [csrf_header]},
)
def seeds(
    request: Request,
    response: Response,
    batch: SeedBatch,
    key: Key,
) -> BatchResult:
    response.headers["Cache-Control"] = "no-store"
    return review.import_seed_batch(request, key, batch)


@router.get(
    "/candidates",
    operation_id="candidates",
    response_model=CandidatesPage,
    response_model_exclude_none=True,
    responses=errors(401, 403),
)
def candidates(
    request: Request,
    response: Response,
    sourceId: Identifier | SkipJsonSchema[None] = None,
    status: CandidateStatus | SkipJsonSchema[None] = None,
    q: Annotated[str, Query(min_length=1)] | SkipJsonSchema[None] = None,
    cursor: Identifier | SkipJsonSchema[None] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> CandidatesPage:
    response.headers["Cache-Control"] = "no-store"
    return review.get_candidates(
        request,
        source_id=identifier(sourceId) if sourceId else None,
        status=status,
        q=q,
        cursor=identifier(cursor) if cursor else None,
        limit=limit,
    )


@router.put(
    "/candidates/{candidateId}",
    operation_id="completeCandidate",
    response_model_exclude_none=True,
    responses=errors(401, 403, 404, 409, 503),
    openapi_extra={"parameters": [csrf_header]},
)
def complete(
    candidateId: Identifier,
    request: Request,
    response: Response,
    edit: CandidateEdit,
    key: Key,
) -> Candidate:
    response.headers["Cache-Control"] = "no-store"
    return complete_candidate(request, identifier(candidateId), edit, key)


@router.post(
    "/candidate-decisions",
    operation_id="batchDecide",
    response_model_exclude_none=True,
    responses=errors(401, 403, 404, 409, 503),
    openapi_extra={"parameters": [csrf_header]},
)
def batch_review(
    request: Request,
    response: Response,
    decisions: BatchDecisions,
    key: Key,
) -> BatchDecisionResult:
    response.headers["Cache-Control"] = "no-store"
    return batch_decide(request, decisions, key)


@router.post(
    "/candidates/{candidateId}/decision",
    operation_id="decideIntake",
    response_model=Receipt,
    response_model_exclude_none=True,
    responses=errors(401, 403, 404, 409, 503),
    openapi_extra={"parameters": [csrf_header]},
)
def decide_intake(
    candidateId: Identifier,
    request: Request,
    response: Response,
    decision: IntakeDecision,
    key: Key,
) -> Receipt:
    response.headers["Cache-Control"] = "no-store"
    return review.decide(request, identifier(candidateId), decision, key)


@router.post(
    "/recommendations",
    operation_id="recommend",
    response_model_exclude_none=True,
    responses=errors(401, 403, 404, 409, 429, 503),
    openapi_extra={"parameters": [csrf_header]},
)
def recommend(
    request: Request,
    response: Response,
    item: Recommendation,
    key: Key,
    version: Annotated[
        Version | SkipJsonSchema[None], Header(alias="X-Draft-Version")
    ] = None,
) -> Receipt:
    versions = request.headers.getlist("X-Draft-Version")
    if len(request.headers.getlist("Idempotency-Key")) != 1 or (
        versions
        and (
            len(versions) != 1
            or not versions[0].isascii()
            or not versions[0].isdecimal()
        )
    ):
        raise Rejected(422, "INVALID_INPUT", "请求键或草稿版本无效。")
    response.headers["Cache-Control"] = "no-store"
    with request.app.state.engine.begin() as db:
        return accept_input(
            db,
            key,
            item,
            request=request,
            draft_version=version,
            policy=request.app.state.intake_policy,
        )


@router.get(
    "/receipts",
    operation_id="myReceipts",
    response_model_exclude_none=True,
    responses=errors(401, 403),
)
def my_receipts(
    request: Request,
    response: Response,
    draftId: Identifier | SkipJsonSchema[None] = None,
    cursor: Identifier | SkipJsonSchema[None] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> ReceiptsPage:
    response.headers["Cache-Control"] = "no-store"
    with request.app.state.engine.connect() as db:
        return list_own(
            db,
            require_member(db, request),
            identifier(draftId) if draftId else None,
            identifier(cursor) if cursor else None,
            limit,
        )


@router.get(
    "/receipts/{receiptId}",
    operation_id="receipt",
    response_model_exclude_none=True,
    responses=errors(401, 403, 404),
)
def receipt(receiptId: Identifier, request: Request, response: Response) -> Receipt:
    response.headers["Cache-Control"] = "no-store"
    with request.app.state.engine.connect() as db:
        return read(db, require_member(db, request), identifier(receiptId))
