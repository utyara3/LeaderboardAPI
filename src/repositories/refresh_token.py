"""Data access for refresh tokens."""

from collections.abc import Sequence
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.models.refresh_token import RefreshToken


class RefreshTokenRepository:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def list_active(self, only_valid: bool = False) -> Sequence[RefreshToken]:
        """Return non-revoked tokens.

        ``only_valid`` additionally filters out expired tokens (used by
        refresh); logout must see expired-but-not-revoked tokens as well.
        """
        stmt = select(RefreshToken).where(RefreshToken.revoked == False)
        if only_valid:
            stmt = stmt.where(RefreshToken.expires_at > datetime.now(UTC))

        res = await self.db.execute(stmt)
        return res.scalars().all()

    def add(self, token: RefreshToken) -> RefreshToken:
        self.db.add(token)
        return token

    def revoke(self, token: RefreshToken) -> RefreshToken:
        token.revoked = True
        return token
