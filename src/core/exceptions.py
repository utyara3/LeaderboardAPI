"""Application/domain errors.

These exceptions describe what went wrong in the business logic only. Mapping
them to HTTP status codes is the responsibility of the HTTP layer.
"""


class AppError(Exception):
    default_detail: str = "Internal server error"

    def __init__(self, detail: str | None = None) -> None:
        self.detail = detail if detail is not None else self.default_detail
        super().__init__(self.detail)


class DuplicateResourceError(AppError):
    default_detail = "Resource already exists"


class InvalidCredentialsError(AppError):
    default_detail = "Invalid credentials"


class InvalidPasswordError(AppError):
    default_detail = "Invalid credentials"


class TokenError(AppError):
    default_detail = "Invalid or expired refresh_token"


class InvalidRefreshTokenError(TokenError):
    """Unknown refresh token on logout (kept distinct from TokenError)."""

    default_detail = "Invalid refresh token"


class EntityNotFoundError(AppError):
    default_detail = "Entity not found"


class InvalidOwnerError(AppError):
    """The requested leaderboard owner does not exist."""

    default_detail = "Invalid leaderboard owner"


class ForbiddenError(AppError):
    default_detail = "Not enough permissions"


class ValidationError(AppError):
    default_detail = "Validation error"
