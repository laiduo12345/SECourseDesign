from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, Field, SecretStr, field_validator
from pydantic.json_schema import SkipJsonSchema

Identifier = Annotated[str, Field(pattern=r"^[1-9][0-9]*$")]
NonEmpty = Annotated[str, Field(min_length=1)]


class Credentials(BaseModel, extra="forbid"):
    login: NonEmpty
    password: SecretStr = Field(min_length=1)

    @field_validator("login")
    @classmethod
    def nonempty_login(cls, value: str) -> str:
        if not value.strip() or "\x00" in value:
            raise ValueError("invalid login")
        return value


class Register(BaseModel, extra="forbid"):
    memberId: Identifier


class Session(BaseModel, extra="forbid"):
    # Optional fields are omitted, never serialized as JSON null.
    csrfToken: NonEmpty
    memberId: Identifier | SkipJsonSchema[None] = None
    roles: list[NonEmpty] | SkipJsonSchema[None] = None
    grantedBoards: list[Identifier] | SkipJsonSchema[None] = None
    expiresAt: datetime | SkipJsonSchema[None] = None
