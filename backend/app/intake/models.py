from typing import Literal, Self

from pydantic import AnyHttpUrl, BaseModel, model_validator
from pydantic.json_schema import SkipJsonSchema

from ..drafts.models import OriginalUrl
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
