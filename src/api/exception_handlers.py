from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from src.core.exceptions import (
    AppError,
    DuplicateResourceError,
    EntityNotFoundError,
    ForbiddenError,
    InvalidCredentialsError,
    InvalidOwnerError,
    InvalidPasswordError,
    InvalidRefreshTokenError,
    TokenError,
    ValidationError,
)

# HTTP-specific knowledge lives here, not in the services raising these errors.
ERROR_STATUS_CODES: dict[type[AppError], int] = {
    AppError: 500,
    DuplicateResourceError: 400,
    InvalidCredentialsError: 401,
    InvalidPasswordError: 400,
    TokenError: 401,
    InvalidRefreshTokenError: 400,
    EntityNotFoundError: 404,
    InvalidOwnerError: 400,
    ForbiddenError: 403,
    ValidationError: 400,
}


def status_code_for(exc: AppError) -> int:
    for error_type in type(exc).__mro__:
        if error_type in ERROR_STATUS_CODES:
            return ERROR_STATUS_CODES[error_type]
    return 500


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def app_error_handler(request: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(
            status_code=status_code_for(exc), content={"detail": exc.detail}
        )
