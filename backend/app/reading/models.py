from datetime import datetime

from pydantic import BaseModel
from pydantic.json_schema import SkipJsonSchema

from ..identity.models import Identifier, NonEmpty


class BoardRef(BaseModel, extra="forbid"):
    id: Identifier
    name: NonEmpty


class TagRef(BaseModel, extra="forbid"):
    id: Identifier
    name: NonEmpty


class SourceRef(BaseModel, extra="forbid"):
    id: Identifier
    name: NonEmpty


class Catalog(BaseModel, extra="forbid"):
    boards: list[BoardRef]
    tags: list[TagRef]
    sources: list[SourceRef]


class PostSummary(BaseModel, extra="forbid"):
    id: Identifier
    boardId: Identifier
    title: NonEmpty
    kind: NonEmpty
    publishedAt: datetime
    tags: list[NonEmpty]
    authorId: Identifier | SkipJsonSchema[None] = None


class PostPage(BaseModel, extra="forbid"):
    items: list[PostSummary]
    nextCursor: NonEmpty | SkipJsonSchema[None] = None


class PostDetail(BaseModel, extra="forbid"):
    version: int
    summary: PostSummary
    # TODO(I1-07): 补全正文 / 外链来源 / 问答答案等详情字段。
