from typing import Annotated, Literal, Self

from pydantic import AnyHttpUrl, BaseModel, Field, RootModel, field_validator, model_validator
from pydantic.json_schema import SkipJsonSchema

from ..drafts.models import OriginalUrl
from ..errors import Error
from ..identity.models import Identifier, NonEmpty


class SeedItem(BaseModel, extra="forbid"):
    title: NonEmpty
    originalUrl: OriginalUrl
    source: NonEmpty
    boardId: Identifier

    @model_validator(mode="after")
    def check_input(self) -> Self:
        for name in self.model_fields_set:
            value = getattr(self, name)
            if not value or not value.strip() or "\x00" in value:
                raise ValueError("invalid input")
        if any(c.isspace() for c in self.originalUrl):
            raise ValueError("invalid URL")
        # Validate without rewriting the member's original input.
        AnyHttpUrl(self.originalUrl)
        return self


class SeedRow(SeedItem):
    """One row of an administrator seed batch (rowKey is unique within the batch)."""

    rowKey: NonEmpty

    @field_validator("rowKey")
    @classmethod
    def indexable_key(cls, value: str) -> str:
        # intake_records indexes the unmodified key together with a bigint.
        if len(value.encode("utf-8")) > 2600:
            raise ValueError("rowKey exceeds 2600 UTF-8 bytes")
        return value


class SeedBatch(BaseModel, extra="forbid"):
    reason: NonEmpty
    items: list[SeedRow] = Field(min_length=1)

    @field_validator("reason")
    @classmethod
    def reason_is_present(cls, value: str) -> str:
        if not value.strip() or "\x00" in value:
            raise ValueError("invalid selection reason")
        return value

    @model_validator(mode="after")
    def unique_row_keys(self) -> Self:
        keys = [row.rowKey for row in self.items]
        if len(keys) != len(set(keys)):
            raise ValueError("duplicate rowKey in seed batch")
        return self


class Recommendation(SeedItem):
    reason: NonEmpty
    summary: NonEmpty | SkipJsonSchema[None] = None
    draftId: Identifier | SkipJsonSchema[None] = None


Outcome = Literal["published", "linked", "pending", "returned", "failed"]


class Receipt(BaseModel, extra="forbid"):
    receiptId: Identifier
    outcome: Outcome
    postId: Identifier | SkipJsonSchema[None] = None
    candidateId: Identifier | SkipJsonSchema[None] = None
    reason: NonEmpty | SkipJsonSchema[None] = None
    mergedInto: Identifier | SkipJsonSchema[None] = None


class ReceiptEntry(BaseModel, extra="forbid"):
    receiptId: Identifier
    title: NonEmpty
    outcome: Outcome
    draftId: Identifier | SkipJsonSchema[None] = None


class ReceiptsPage(BaseModel, extra="forbid"):
    items: list[ReceiptEntry]
    nextCursor: Identifier | SkipJsonSchema[None] = None


class BatchResult(BaseModel, extra="forbid"):
    receipts: list[Receipt]


CandidateStatus = Literal["pending", "published", "linked", "returned", "merged"]


class CandidateMatch(BaseModel, extra="forbid"):
    resourceId: Identifier
    title: NonEmpty
    similarity: float = Field(ge=0, le=1)


class HarvestInput(BaseModel, extra="forbid"):
    kind: Literal["harvest"]
    receiptId: Identifier
    runId: Identifier
    sourceId: Identifier
    sourceName: str


class MemberInput(BaseModel, extra="forbid"):
    kind: Literal["member"]
    receiptId: Identifier
    memberId: Identifier


class SeedInput(BaseModel, extra="forbid"):
    kind: Literal["seed"]
    receiptId: Identifier
    seedId: Identifier


CandidateInput = Annotated[HarvestInput | MemberInput | SeedInput, Field(discriminator="kind")]


ReviewVersion = Annotated[int, Field(strict=True, ge=1)]


class CandidateEdit(BaseModel, extra="forbid"):
    version: ReviewVersion
    title: NonEmpty
    boardId: Identifier
    originalUrl: OriginalUrl | SkipJsonSchema[None] = None
    summary: str | SkipJsonSchema[None] = None
    source: NonEmpty | SkipJsonSchema[None] = None
    attribution: NonEmpty | SkipJsonSchema[None] = None

    @model_validator(mode="after")
    def validate_fields(self) -> Self:
        for field in self.model_fields_set - {"version"}:
            value = getattr(self, field)
            if value is None or "\x00" in value or (field != "summary" and not value.strip()):
                raise ValueError("invalid candidate metadata")
        if self.originalUrl:
            AnyHttpUrl(self.originalUrl)
        return self


class Candidate(BaseModel, extra="forbid"):
    candidateId: Identifier
    version: ReviewVersion
    source: NonEmpty | SkipJsonSchema[None] = None
    status: CandidateStatus
    title: NonEmpty | SkipJsonSchema[None] = None
    summary: str | SkipJsonSchema[None] = None
    originalUrl: OriginalUrl | SkipJsonSchema[None] = None
    sourceId: Identifier | SkipJsonSchema[None] = None
    boardId: Identifier | SkipJsonSchema[None] = None
    reason: NonEmpty
    submittedReason: NonEmpty | SkipJsonSchema[None] = None
    matches: list[CandidateMatch]
    mergedInto: Identifier | SkipJsonSchema[None] = None
    receiptIds: list[Identifier] | SkipJsonSchema[None] = None
    inputs: list[CandidateInput] | SkipJsonSchema[None] = None
    attribution: NonEmpty | SkipJsonSchema[None] = None


class CandidatesPage(BaseModel, extra="forbid"):
    items: list[Candidate]
    nextCursor: Identifier | SkipJsonSchema[None] = None


class DecisionReason(BaseModel, extra="forbid"):
    reason: NonEmpty

    @field_validator("reason")
    @classmethod
    def reason_is_present(cls, value: str) -> str:
        if not value.strip() or "\x00" in value:
            raise ValueError("invalid decision reason")
        return value


class ApproveReturn(DecisionReason):
    action: Literal["approve", "return"]


class LinkDecision(DecisionReason):
    action: Literal["link"]
    resourceId: Identifier


class IntakeDecision(RootModel[ApproveReturn | LinkDecision]):
    """One of approve/return or link, matching the OpenAPI oneOf body."""

    model_config = {"json_schema_extra": {"description": "人工审核决定"}}


class ReviewItem(BaseModel, extra="forbid"):
    candidateId: Identifier
    version: ReviewVersion
    decision: IntakeDecision


class BatchDecisions(BaseModel, extra="forbid"):
    items: list[ReviewItem] = Field(min_length=1)


class ReviewResult(BaseModel, extra="forbid"):
    candidateId: Identifier
    result: Receipt | Error


class BatchDecisionResult(BaseModel, extra="forbid"):
    items: list[ReviewResult]
