from collections.abc import Sequence

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.models.leaderboard import Leaderboard


class LeaderboardRepository:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def get_by_slug(self, slug: str) -> Leaderboard | None:
        res = await self.db.execute(select(Leaderboard).where(Leaderboard.slug == slug))
        return res.scalar_one_or_none()

    async def list(self, limit: int, offset: int) -> Sequence[Leaderboard]:
        res = await self.db.execute(select(Leaderboard).limit(limit).offset(offset))
        return res.scalars().all()

    async def count(self) -> int:
        res = await self.db.execute(select(func.count()).select_from(Leaderboard))
        return res.scalar() or 0

    def add(self, leaderboard: Leaderboard) -> Leaderboard:
        self.db.add(leaderboard)
        return leaderboard

    async def save(self, leaderboard: Leaderboard) -> Leaderboard:
        """Stage updates to an existing leaderboard without committing."""
        self.db.add(leaderboard)
        await self.db.flush()
        return leaderboard

    async def delete(self, leaderboard: Leaderboard) -> None:
        await self.db.delete(leaderboard)
