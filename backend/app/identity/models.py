from datetime import datetime
from typing import Annotated

from pydantic import AnyHttpUrl, BaseModel, Field, SecretStr, TypeAdapter, field_validator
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


_http_url = TypeAdapter(AnyHttpUrl)


class ProfileInput(BaseModel, extra="forbid"):
    nickname: NonEmpty
    avatarUrl: str | SkipJsonSchema[None] = None
    bio: str | SkipJsonSchema[None] = None
    techStack: str | SkipJsonSchema[None] = None

    @field_validator("nickname", "avatarUrl", "bio", "techStack", mode="before")
    @classmethod
    def normalize_text(cls, value: object) -> str:
        if not isinstance(value, str) or "\x00" in value:
            raise ValueError("invalid profile field")
        return value.strip()

    @field_validator("avatarUrl")
    @classmethod
    def avatar_http_url(cls, value: str) -> str:
        if value:
            _http_url.validate_python(value)
        return value


class Profile(BaseModel, extra="forbid"):
    memberId: Identifier
    profile: ProfileInput
    publicCount: Annotated[int, Field(ge=0)]
    eligibleForNomination: bool | SkipJsonSchema[None] = None
    externalLinkAllowed: bool | SkipJsonSchema[None] = None


class Session(BaseModel, extra="forbid"):
    # Optional fields are omitted, never serialized as JSON null.
    csrfToken: NonEmpty
    memberId: Identifier | SkipJsonSchema[None] = None
    roles: list[NonEmpty] | SkipJsonSchema[None] = None
    grantedBoards: list[Identifier] | SkipJsonSchema[None] = None
    expiresAt: datetime | SkipJsonSchema[None] = None
