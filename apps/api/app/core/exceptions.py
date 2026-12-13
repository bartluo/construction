"""统一业务异常与 FastAPI 异常处理。

对外响应遵循 docs/engineering/10_API_CONVENTIONS.md 的错误结构；
内部异常堆栈只进日志，不返回给普通客户端。
"""

from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.logging import mask_sensitive
from app.core.request_context import get_request_id


class AppException(Exception):
    """所有可预期异常的基类。"""

    http_status: int = 400
    error_code: str = "BUSINESS_RULE_VIOLATED"

    def __init__(self, message: str, *, details: list[dict[str, str]] | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details or []


class UnauthenticatedError(AppException):
    http_status = 401
    error_code = "UNAUTHENTICATED"


class ForbiddenError(AppException):
    http_status = 403
    error_code = "PERMISSION_DENIED"


class NotFoundError(AppException):
    http_status = 404
    error_code = "NOT_FOUND"


class ConflictError(AppException):
    http_status = 409
    error_code = "CONFLICT"


class BusinessRuleError(AppException):
    http_status = 422
    error_code = "BUSINESS_RULE_VIOLATED"


class DependencyUnavailableError(AppException):
    http_status = 503
    error_code = "DEPENDENCY_UNAVAILABLE"


def _error_body(code: str, message: str, details: list[dict[str, str]] | None = None) -> dict:
    return {
        "error": {
            "code": code,
            "message": mask_sensitive(message),
            "details": details or [],
        },
        "request_id": get_request_id(),
    }


def register_exception_handlers(app: FastAPI) -> None:
    # 注册 Starlette 基类：路由 404 与 FastAPI HTTPException（其子类）都会被统一包装
    @app.exception_handler(StarletteHTTPException)
    async def _handle_http_exception(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        code_map = {
            400: "VALIDATION_ERROR",
            401: "UNAUTHENTICATED",
            403: "PERMISSION_DENIED",
            404: "NOT_FOUND",
            409: "CONFLICT",
            429: "RATE_LIMITED",
        }
        return JSONResponse(
            status_code=exc.status_code,
            content=_error_body(
                code_map.get(exc.status_code, "HTTP_ERROR"),
                str(exc.detail),
            ),
        )

    @app.exception_handler(RequestValidationError)
    async def _handle_validation(_: Request, exc: RequestValidationError) -> JSONResponse:
        details = [
            {
                "field": ".".join(str(item) for item in err.get("loc", [])),
                "message": err.get("msg", ""),
            }
            for err in exc.errors()
        ]
        return JSONResponse(
            status_code=422,
            content=_error_body("VALIDATION_ERROR", "请求参数校验失败", details),
        )

    @app.exception_handler(AppException)
    async def _handle_app_exception(_: Request, exc: AppException) -> JSONResponse:
        return JSONResponse(
            status_code=exc.http_status,
            content=_error_body(exc.error_code, exc.message, exc.details),
        )

    @app.exception_handler(Exception)
    async def _handle_unexpected(request: Request, exc: Exception) -> JSONResponse:
        # 堆栈只记录到服务端日志，对外仅返回 request_id 便于追踪
        logger = getattr(request.app.state, "logger", None) or logging.getLogger("construction_pm")
        logger.exception("unhandled exception: %s", type(exc).__name__)
        # 500 由 ServerErrorMiddleware 在最外层处理，需显式回填 X-Request-ID
        return JSONResponse(
            status_code=500,
            content=_error_body(
                "INTERNAL_ERROR",
                "服务内部错误，请凭 request_id 联系管理员",
            ),
            headers={"X-Request-ID": get_request_id()},
        )
