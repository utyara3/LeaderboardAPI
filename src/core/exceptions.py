class AppError(Exception):
    status_code: int = 500
    default_detail: str = "Internal server error"

    def __init__(
        self, detail: str | None = None, *, status_code: int | None = None
    ) -> None:
        self.detail = detail if detail is not None else self.default_detail
        self.status_code = status_code if status_code is not None else self.status_code
        super().__init__(self.detail)


class DuplicateResourceError(AppError):
    status_code = 400
    default_detail = "Resource already exists"


class InvalidCredentialsError(AppError):
    status_code = 401
    default_detail = "Invalid credentials"


class InvalidPasswordError(AppError):
    status_code = 400
    default_detail = "Invalid credentials"


class TokenError(AppError):
    status_code = 401
    default_detail = "Invalid or expired refresh_token"


class InvalidRefreshTokenError(TokenError):
    """Logout reports an unknown refresh token as 400, unlike refresh (401)."""

    status_code = 400
    default_detail = "Invalid refresh token"


class EntityNotFoundError(AppError):
    status_code = 404
    default_detail = "Entity not found"


class ForbiddenError(AppError):
    status_code = 403
    default_detail = "Not enough permissions"


class ValidationError(AppError):
    status_code = 400
    default_detail = "Validation error"
