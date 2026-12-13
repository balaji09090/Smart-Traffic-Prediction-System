"""
Custom exceptions and error handling for Smart Traffic Prediction API.

Provides consistent error response format across all endpoints.
"""

from typing import Any, Optional
from fastapi import HTTPException, Request, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel


class ErrorDetail(BaseModel):
    """Structured error detail."""
    code: str
    message: str
    field: Optional[str] = None
    context: Optional[dict[str, Any]] = None


class ErrorResponse(BaseModel):
    """Standard error response format."""
    error: ErrorDetail
    request_id: Optional[str] = None


class AppException(HTTPException):
    """Base application exception with structured error detail."""

    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        field: Optional[str] = None,
        context: Optional[dict[str, Any]] = None,
        headers: Optional[dict[str, str]] = None,
    ):
        detail = ErrorDetail(
            code=code,
            message=message,
            field=field,
            context=context,
        ).model_dump()
        super().__init__(status_code=status_code, detail=detail, headers=headers)
        self.error_code = code
        self.error_message = message
        self.error_field = field
        self.error_context = context


class ValidationError(AppException):
    """Request validation error."""
    def __init__(self, message: str, field: Optional[str] = None, context: Optional[dict] = None):
        super().__init__(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            code="VALIDATION_ERROR",
            message=message,
            field=field,
            context=context,
        )


class NotFoundError(AppException):
    """Resource not found error."""
    def __init__(self, resource: str, identifier: Optional[str] = None):
        msg = f"{resource} not found"
        if identifier:
            msg += f": {identifier}"
        super().__init__(
            status_code=status.HTTP_404_NOT_FOUND,
            code="NOT_FOUND",
            message=msg,
            context={"resource": resource, "identifier": identifier},
        )


class UnauthorizedError(AppException):
    """Authentication error."""
    def __init__(self, message: str = "Authentication required"):
        super().__init__(
            status_code=status.HTTP_401_UNAUTHORIZED,
            code="UNAUTHORIZED",
            message=message,
            headers={"WWW-Authenticate": "Bearer"},
        )


class ForbiddenError(AppException):
    """Authorization error."""
    def __init__(self, message: str = "Access denied"):
        super().__init__(
            status_code=status.HTTP_403_FORBIDDEN,
            code="FORBIDDEN",
            message=message,
        )


class ConflictError(AppException):
    """Resource conflict error."""
    def __init__(self, message: str, field: Optional[str] = None):
        super().__init__(
            status_code=status.HTTP_409_CONFLICT,
            code="CONFLICT",
            message=message,
            field=field,
        )


class ServiceUnavailableError(AppException):
    """External service unavailable error."""
    def __init__(self, service: str, message: Optional[str] = None):
        msg = message or f"{service} service is currently unavailable"
        super().__init__(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            code="SERVICE_UNAVAILABLE",
            message=msg,
            context={"service": service},
        )


class ExternalServiceError(AppException):
    """External API error."""
    def __init__(self, service: str, message: str, context: Optional[dict] = None):
        super().__init__(
            status_code=status.HTTP_502_BAD_GATEWAY,
            code="EXTERNAL_SERVICE_ERROR",
            message=f"{service} error: {message}",
            context={"service": service, **(context or {})},
        )


class InternalError(AppException):
    """Internal server error."""
    def __init__(self, message: str = "An internal error occurred", context: Optional[dict] = None):
        super().__init__(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            code="INTERNAL_ERROR",
            message=message,
            context=context,
        )


# Exception handlers for FastAPI
async def app_exception_handler(request: Request, exc: AppException) -> JSONResponse:
    """Handle custom application exceptions."""
    request_id = request.headers.get("X-Request-ID")
    return JSONResponse(
        status_code=exc.status_code,
        content=ErrorResponse(
            error=ErrorDetail(
                code=exc.error_code,
                message=exc.error_message,
                field=exc.error_field,
                context=exc.error_context,
            ),
            request_id=request_id,
        ).model_dump(),
        headers=exc.headers,
    )


async def http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
    """Handle standard FastAPI HTTPException with consistent format."""
    request_id = request.headers.get("X-Request-ID")

    # If detail is already a dict (from our AppException), use it
    if isinstance(exc.detail, dict):
        error_detail = ErrorDetail(**exc.detail)
    else:
        # Otherwise create standard error detail
        error_detail = ErrorDetail(
            code="HTTP_ERROR",
            message=str(exc.detail),
        )

    return JSONResponse(
        status_code=exc.status_code,
        content=ErrorResponse(
            error=error_detail,
            request_id=request_id,
        ).model_dump(),
        headers=exc.headers,
    )


async def validation_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Handle Pydantic validation errors."""
    from pydantic import ValidationError as PydanticValidationError

    request_id = request.headers.get("X-Request-ID")

    if isinstance(exc, PydanticValidationError):
        errors = exc.errors()
        if errors:
            first_error = errors[0]
            field = ".".join(str(loc) for loc in first_error["loc"])
            message = first_error["msg"]
        else:
            field = None
            message = "Validation failed"
    else:
        field = None
        message = str(exc)

    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content=ErrorResponse(
            error=ErrorDetail(
                code="VALIDATION_ERROR",
                message=message,
                field=field,
                context={"errors": errors} if isinstance(exc, PydanticValidationError) else None,
            ),
            request_id=request_id,
        ).model_dump(),
    )


async def general_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Catch-all for unhandled exceptions."""
    request_id = request.headers.get("X-Request-ID")

    # Log the full exception for debugging
    import logging
    logging.error(
    "Unhandled exception occurred: %s: %s",
    type(exc).__name__,
    str(exc),
    exc_info=(type(exc), exc, exc.__traceback__)
)

    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content=ErrorResponse(
            error=ErrorDetail(
                code="INTERNAL_ERROR",
                message="An unexpected error occurred",
                context={"type": type(exc).__name__},
            ),
            request_id=request_id,
        ).model_dump(),
    )


def register_exception_handlers(app):
    """Register all exception handlers with FastAPI app."""
    app.add_exception_handler(AppException, app_exception_handler)
    app.add_exception_handler(HTTPException, http_exception_handler)
    app.add_exception_handler(Exception, general_exception_handler)