"""RFC 9457 problem+json errors (System Design §2.3, §7).

Services raise ApiError with a stable `code` that the UI translates (sw/en).
"""

from collections.abc import Mapping
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

PROBLEM_JSON = "application/problem+json"


class ApiError(Exception):
    def __init__(
        self,
        status: int,
        code: str,
        title: str,
        detail: str | None = None,
        headers: dict[str, str] | None = None,
        extra: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(title)
        self.status = status
        self.code = code
        self.title = title
        self.detail = detail
        self.headers = headers
        # Extra problem members (RFC 9457 §3.2), e.g. {"row": 3} for a receipt grid row.
        self.extra = extra


def unauthorized(code: str = "NOT_AUTHENTICATED", title: str = "Not authenticated") -> ApiError:
    return ApiError(401, code, title, headers={"WWW-Authenticate": "Bearer"})


def forbidden(code: str = "FORBIDDEN", title: str = "Permission denied") -> ApiError:
    return ApiError(403, code, title)


def not_found(code: str = "NOT_FOUND", title: str = "Not found") -> ApiError:
    return ApiError(404, code, title)


def conflict(code: str, title: str) -> ApiError:
    return ApiError(409, code, title)


def business_rule(
    code: str, title: str, detail: str | None = None, extra: dict[str, Any] | None = None
) -> ApiError:
    return ApiError(422, code, title, detail, extra=extra)


def _problem(
    status: int,
    code: str,
    title: str,
    detail: str | None = None,
    errors: list[dict[str, Any]] | None = None,
    headers: Mapping[str, str] | None = None,
    extra: Mapping[str, Any] | None = None,
) -> JSONResponse:
    body: dict[str, Any] = {**(extra or {})}
    body |= {"type": "about:blank", "title": title, "status": status, "code": code}
    if detail:
        body["detail"] = detail
    if errors:
        body["errors"] = errors
    return JSONResponse(
        body, status_code=status, media_type=PROBLEM_JSON, headers=dict(headers or {})
    )


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def _api_error(_: Request, exc: ApiError) -> JSONResponse:
        return _problem(
            exc.status, exc.code, exc.title, exc.detail, headers=exc.headers, extra=exc.extra
        )

    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, exc: RequestValidationError) -> JSONResponse:
        errors = [
            {"loc": list(e.get("loc", ())), "msg": e.get("msg"), "type": e.get("type")}
            for e in exc.errors()
        ]
        return _problem(400, "VALIDATION_ERROR", "Invalid request", errors=errors)

    @app.exception_handler(StarletteHTTPException)
    async def _http(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        return _problem(exc.status_code, "HTTP_ERROR", str(exc.detail), headers=exc.headers)
