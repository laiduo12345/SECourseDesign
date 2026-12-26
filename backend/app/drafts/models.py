from datetime import datetime
from typing import Annotated, Literal, Self

from pydantic import AnyHttpUrl, BaseModel, Field, field_validator, model_validator
from pydantic.json_schema import SkipJsonSchema

from ..identity.models import Identifier, NonEmpty

Version = Annotated[int, Field(ge=1)]
OriginalUrl = Annotated[str, Field(pattern=r"^https?://", json_schema_extra={"format": "uri"})]


class Draft(BaseModel, extra="forbid"):
    kind: Literal["article", "discussion", "question", "external"]
    title: NonEmpty | SkipJsonSchema[None] = None
    boardId: Identifier | SkipJsonSchema[None] = None
    bodyMarkdown: NonEmpty | SkipJsonSchema[None] = None
    tags: list[NonEmpty] | SkipJsonSchema[None] = None
    originalUrl: OriginalUrl | SkipJsonSchema[None] = None
    source: NonEmpty | SkipJsonSchema[None] = None
    reason: NonEmpty | SkipJsonSchema[None] = None

    @field_validator("originalUrl")
    @classmethod
    def check_url(cls, value: str | None) -> str:
        if not value or any(c.isspace() for c in value):
            raise ValueError("invalid URL")
        AnyHttpUrl(value)
        return value  # Retain the author's URL, including its original spelling.

    @model_validator(mode="after")
    def check_fields(self) -> Self:
        # An incomplete field is omitted. Explicit null is not in the Draft contract.
        for key in self.model_fields_set:
            value = getattr(self, key)
            if value is None or (isinstance(value, str) and "\x00" in value):
                raise ValueError("invalid field")
        if self.kind != "external" and (self.originalUrl or self.source or self.reason):
            raise ValueError("external fields require an external draft")
        if self.tags is not None:
            if any("\x00" in name or not name.strip() for name in self.tags):
                raise ValueError("invalid tag")
            self.tags = sorted(set(self.tags))
        return self


class DraftResult(BaseModel, extra="forbid"):
    draftId: Identifier
    version: Version
    updatedAt: datetime


class DraftView(DraftResult):
    state: Literal["draft", "pending"]
    content: Draft


class DraftsPage(BaseModel, extra="forbid"):
    items: list[DraftView]
    nextCursor: NonEmpty | SkipJsonSchema[None] = None
