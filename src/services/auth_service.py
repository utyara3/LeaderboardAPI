import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from src.auth.utils import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
    verify_refresh_token,
)
from src.core.config import settings
from src.core.exceptions import (
    DuplicateResourceError,
    EntityNotFoundError,
    InvalidCredentialsError,
    InvalidPasswordError,
    InvalidRefreshTokenError,
    TokenError,
)
from src.models.refresh_token import RefreshToken
from src.models.user import User
from src.repositories.refresh_token import RefreshTokenRepository
from src.repositories.user import UserRepository
from src.schemas.user import TokenResponse, UserCreate, UserResponse


class AuthService:
    def __init__(
        self,
        db: AsyncSession,
        users: UserRepository,
        refresh_tokens: RefreshTokenRepository,
    ) -> None:
        self.db = db
        self.users = users
        self.refresh_tokens = refresh_tokens

    async def _issue_tokens(
        self, user: User, *, include_user: bool = False
    ) -> TokenResponse:
        access_token = create_access_token(data={"sub": str(user.id)})
        plain_refresh, hashed_refresh = create_refresh_token()

        expires_at = datetime.now(UTC) + timedelta(
            days=settings.REFRESH_TOKEN_EXPIRE_DAYS
        )
        self.refresh_tokens.add(
            RefreshToken(
                user_id=user.id, token_hash=hashed_refresh, expires_at=expires_at
            )
        )
        await self.db.commit()

        return TokenResponse(
            access_token=access_token,
            refresh_token=plain_refresh,
            token_type="bearer",
            user=UserResponse.model_validate(user) if include_user else None,
        )

    async def register(self, user_data: UserCreate) -> TokenResponse:
        if await self.users.get_by_email(user_data.email):
            raise DuplicateResourceError(
                "Account with this email is already exists"
            )

        if await self.users.get_by_username(user_data.username):
            raise DuplicateResourceError(
                "Account with this username is already exists"
            )

        user = self.users.add(
            User(
                username=user_data.username,
                email=user_data.email,
                hashed_password=hash_password(user_data.password),
            )
        )
        await self.db.commit()
        await self.db.refresh(user)

        return await self._issue_tokens(user, include_user=True)

    async def login(self, username: str, password: str) -> TokenResponse:
        user = await self.users.get_by_username(username)

        if not user:
            raise InvalidCredentialsError()

        if not verify_password(password, user.hashed_password):
            raise InvalidPasswordError()

        return await self._issue_tokens(user, include_user=True)

    async def refresh(self, refresh_token: str) -> TokenResponse:
        tokens = await self.refresh_tokens.list_active(only_valid=True)
        valid_token = next(
            (
                token
                for token in tokens
                if verify_refresh_token(refresh_token, token.token_hash)
            ),
            None,
        )

        if not valid_token:
            raise TokenError()

        user = await self.users.get_by_id(valid_token.user_id)

        if not user:
            raise TokenError("User not found")

        self.refresh_tokens.revoke(valid_token)
        return await self._issue_tokens(user)

    async def logout(self, refresh_token: str) -> dict[str, str]:
        for token in await self.refresh_tokens.list_active():
            if verify_refresh_token(refresh_token, token.token_hash):
                self.refresh_tokens.revoke(token)
                await self.db.commit()
                return {"message": "Logged out successfully"}

        raise InvalidRefreshTokenError()

    async def get_current_user(self, token: str) -> UserResponse:
        payload = decode_token(token)

        if not payload:
            raise TokenError("Token is invalid.")

        user = await self.users.get_by_id(uuid.UUID(payload["sub"]))

        if user is None:
            raise EntityNotFoundError("User not found.")

        return UserResponse.model_validate(user)
