from datetime import datetime

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from pydantic.json_schema import SkipJsonSchema
from sqlalchemy.exc import SQLAlchemyError
from starlette.exceptions import HTTPException


class Error(BaseModel, extra="forbid"):
    code: str = Field(min_length=1)
    message: str = Field(min_length=1)
    retryAt: datetime | SkipJsonSchema[None] = None


class Rejected(Exception):
    def __init__(self, status: int, code: str, message: str, retry_at: datetime | None = None):
        super().__init__(code)
        self.status = status
        self.error = Error(code=code, message=message, retryAt=retry_at)


def install_handlers(app: FastAPI) -> None:
    @app.exception_handler(Rejected)
    async def reject(_: Request, exc: Rejected):
        return JSONResponse(exc.error.model_dump(mode="json", exclude_none=True), exc.status)

    @app.exception_handler(RequestValidationError)
    async def invalid(_: Request, exc: RequestValidationError):
        # The framework's default detail can include the submitted password.
        return JSONResponse({"code": "INVALID_INPUT", "message": "请求字段不满足约束。"}, 422)

    @app.exception_handler(HTTPException)
    async def http_error(_: Request, exc: HTTPException):
        code = {404: "NOT_FOUND", 405: "METHOD_NOT_ALLOWED"}.get(exc.status_code, "HTTP_ERROR")
        return JSONResponse(
            {"code": code, "message": "请求无法处理。"}, exc.status_code, headers=exc.headers
        )

    @app.exception_handler(SQLAlchemyError)
    async def database_error(_: Request, exc: SQLAlchemyError):
        # Never send or log SQL parameters, connection strings or driver details.
        return JSONResponse({"code": "UNAVAILABLE", "message": "数据库暂时不可用。"}, 503)
