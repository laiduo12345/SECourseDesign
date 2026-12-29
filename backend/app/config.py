from urllib.parse import urlsplit

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url


class Settings(BaseSettings):
    model_config = SettingsConfigDict(hide_input_in_errors=True)

    database_url: SecretStr
    public_origin: str
    csrf_secret: SecretStr = Field(min_length=32)
    session_hours: int = Field(default=8, ge=1, le=8760)
    rate_window_seconds: int = Field(default=600, gt=0)
    registration_limit: int = Field(default=10, gt=0)
    login_limit: int = Field(default=5, gt=0)
    login_ip_limit: int = Field(default=50, gt=0)

    @field_validator("database_url")
    @classmethod
    def postgres(cls, url: SecretStr) -> SecretStr:
        if make_url(url.get_secret_value()).drivername != "postgresql+psycopg":
            raise ValueError("DATABASE_URL must use postgresql+psycopg")
        return url

    @field_validator("public_origin")
    @classmethod
    def origin(cls, value: str) -> str:
        parsed = urlsplit(value)
        if (
            parsed.scheme != "https"
            or not parsed.hostname
            or parsed.port == 0
            or any(ch.isspace() for ch in value)
            or parsed.username is not None
            or value != f"https://{parsed.netloc}"
        ):
            raise ValueError("PUBLIC_ORIGIN must be an HTTPS origin without a path")
        return value
