"""Public models for I2-L03/L04/L05 source management and harvest history."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import AnyHttpUrl, BaseModel, Field, field_validator, model_serializer
from pydantic.json_schema import SkipJsonSchema

from ..drafts.models import OriginalUrl
from ..identity.models import Identifier, NonEmpty
from ..intake.models import Receipt
from .jobs import RunResult


class Ack(BaseModel, extra="forbid"):
    accepted: bool


class Suggestion(BaseModel, extra="forbid"):
    url: OriginalUrl
    reason: NonEmpty

    @field_validator("url")
    @classmethod
    def valid_url(cls, value: str) -> str:
        if any(ch.isspace() for ch in value) or "\x00" in value:
            raise ValueError("invalid subscription URL")
        AnyHttpUrl(value)
        return value

    @field_validator("reason")
    @classmethod
    def valid_reason(cls, value: str) -> str:
        if not value.strip() or "\x00" in value:
            raise ValueError("invalid suggestion reason")
        return value


class SuggestionRecord(BaseModel, extra="forbid"):
    id: Identifier
    memberId: Identifier
    suggestion: Suggestion


class SuggestionsPage(BaseModel, extra="forbid"):
    items: list[SuggestionRecord]
    nextCursor: NonEmpty | SkipJsonSchema[None] = None


def _nullable_board_schema(schema: dict) -> None:
    # The two variants are disjoint. Match the hand-written OpenAPI oneOf.
    schema["oneOf"] = schema.pop("anyOf")


class SourceInput(BaseModel, extra="forbid"):
    name: NonEmpty
    feedUrl: OriginalUrl
    protocol: Literal["rss", "atom"]
    domain: NonEmpty
    defaultBoardId: Identifier | None = Field(default=None, json_schema_extra=_nullable_board_schema)
    reputation: int = Field(strict=True, ge=0, le=100)
    intervalMinutes: int = Field(strict=True, ge=1, le=2_147_483_647)
    enabled: bool = Field(strict=True)
    policy: Literal["review", "auto"]

    @field_validator("name", "domain")
    @classmethod
    def present_text(cls, value: str) -> str:
        if not value.strip() or "\x00" in value:
            raise ValueError("invalid source text")
        return value

    @field_validator("feedUrl")
    @classmethod
    def valid_feed_url(cls, value: str) -> str:
        if any(ch.isspace() for ch in value) or "\x00" in value:
            raise ValueError("invalid feed URL")
        AnyHttpUrl(value)
        return value


class NewSource(SourceInput):
    policy: Literal["review"] = "review"


class Source(BaseModel, extra="forbid"):
    sourceId: Identifier
    config: SourceInput
    nextRunAt: datetime


class SourcesPage(BaseModel, extra="forbid"):
    items: list[Source]
    nextCursor: NonEmpty | SkipJsonSchema[None] = None

    @model_serializer(mode="wrap")
    def omit_absent_cursor(self, handler):
        # defaultBoardId=null is meaningful in a Source config and must remain;
        # the page's optional cursor is omitted when there is no next page.
        data = handler(self)
        if data.get("nextCursor") is None:
            data.pop("nextCursor", None)
        return data


class RunEntry(BaseModel, extra="forbid"):
    run: RunResult
    sourceId: Identifier
    batchKey: NonEmpty
    retries: int = Field(ge=0)
    added: int = Field(ge=0)
    duplicates: int = Field(ge=0)
    pending: int = Field(ge=0)
    failed: int = Field(ge=0)
    failure: NonEmpty | SkipJsonSchema[None] = None


class RunsPage(BaseModel, extra="forbid"):
    items: list[RunEntry]
    nextCursor: NonEmpty | SkipJsonSchema[None] = None


class RunItem(BaseModel, extra="forbid"):
    inputKey: NonEmpty
    candidateId: Identifier | SkipJsonSchema[None] = None
    initialOutcome: Literal["published", "linked", "pending", "failed"]
    receipt: Receipt


class RunItemsPage(BaseModel, extra="forbid"):
    items: list[RunItem]
    nextCursor: NonEmpty | SkipJsonSchema[None] = None
