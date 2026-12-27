from typing import Annotated

from fastapi import APIRouter, Depends, Header, Request, Response
from pydantic.json_schema import SkipJsonSchema

from ..community.shared import Key, identifier
from ..drafts.models import Version
from ..errors import Rejected
from ..http import csrf_header, errors, session_cookie
from ..identity.guards import require_member
from ..identity.models import Identifier
from .models import Receipt, Recommendation
from .records import read
from .service import accept_input

router = APIRouter(prefix="/api/v1", dependencies=[Depends(session_cookie)])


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
    "/receipts/{receiptId}",
    operation_id="receipt",
    response_model_exclude_none=True,
    responses=errors(401, 403, 404),
)
def receipt(receiptId: Identifier, request: Request, response: Response) -> Receipt:
    response.headers["Cache-Control"] = "no-store"
    with request.app.state.engine.connect() as db:
        return read(db, require_member(db, request), identifier(receiptId))
