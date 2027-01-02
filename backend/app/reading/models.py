from datetime import UTC, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field, field_validator
from pydantic.json_schema import SkipJsonSchema

from ..drafts.models import OriginalUrl, Version
from ..identity.models import Identifier, NonEmpty

Absent = SkipJsonSchema[None]
Kind = Literal["article", "discussion", "question", "external"]
Quality = Literal["normal", "candidate", "featured", "downranked"]
Count = Annotated[int, Field(ge=0)]


class Option(BaseModel, extra="forbid"):
    id: Identifier
    name: NonEmpty


class Catalog(BaseModel, extra="forbid"):
    boards: list[Option]
    tags: list[Option]
    sources: list[Option]


class PostSummary(BaseModel, extra="forbid"):
    id: Identifier
    title: NonEmpty
    kind: Kind
    boardId: Identifier
    publishedAt: datetime
    tags: list[NonEmpty]
    authorId: Identifier | Absent = None
    authorName: NonEmpty | Absent = None
    source: NonEmpty | Absent = None
    outdated: bool | Absent = None
    quality: Quality | Absent = None
    positiveVotes: Count | Absent = None
    negativeVotes: Count | Absent = None
    highTrustPositiveVotes: Count | Absent = None
    pinned: bool | Absent = None
    locked: bool | Absent = None
    updatedAt: datetime | Absent = None
    excerpt: NonEmpty | Absent = None
    externalUrl: Annotated[str, Field(json_schema_extra={"format": "uri"})] | Absent = (
        None
    )
    recommendedBy: NonEmpty | Absent = None
    externalAuthor: NonEmpty | Absent = None
    myFilter: bool | Absent = None
    featureReason: NonEmpty | Absent = None


class PostPage(BaseModel, extra="forbid"):
    items: list[PostSummary]
    total: Count | Absent = None
    nextCursor: NonEmpty | Absent = None


class Correction(BaseModel, extra="forbid"):
    appliesTo: NonEmpty
    note: NonEmpty
    recordedAt: datetime


class VoteResult(BaseModel, extra="forbid"):
    direction: Literal["positive", "negative"] | Absent = None
    submissionId: Identifier | Absent = None
    status: Literal["personal", "pending", "effective", "excluded", "inactive", "none"]
    acceptedAt: datetime | Absent = None

    @field_validator("acceptedAt")
    @classmethod
    def accepted_at_utc(cls, value: datetime | None) -> datetime | None:
        # A vote read back from PostgreSQL must match its original receipt.
        if value is not None and value.tzinfo is not None:
            return value.astimezone(UTC)
        return value


class Post(BaseModel, extra="forbid"):
    version: Version
    summary: PostSummary
    bodyMarkdown: NonEmpty | Absent = None
    originalUrl: OriginalUrl | Absent = None
    attribution: NonEmpty | Absent = None
    outdated: bool | Absent = None
    corrections: list[Correction] | Absent = None
    myVote: VoteResult | Absent = None
    bookmarked: bool | Absent = None
    reason: NonEmpty | Absent = None
