import uuid
from collections.abc import Sequence

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from src.models.entry import LeaderboardEntry

_SORT_DIRECTIONS = {"asc": "ASC", "desc": "DESC"}


class EntryRepository:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def get_by_player(
        self, leaderboard_id: uuid.UUID, player_id: str
    ) -> LeaderboardEntry | None:
        res = await self.db.execute(
            select(LeaderboardEntry)
            .where(LeaderboardEntry.leaderboard_id == leaderboard_id)
            .where(LeaderboardEntry.player_id == player_id)
        )
        return res.scalar_one_or_none()

    async def list_top(
        self, leaderboard_id: uuid.UUID, limit: int, offset: int
    ) -> Sequence[LeaderboardEntry]:
        res = await self.db.execute(
            select(LeaderboardEntry)
            .where(LeaderboardEntry.leaderboard_id == leaderboard_id)
            .order_by(LeaderboardEntry.rank.asc())
            .limit(limit)
            .offset(offset)
        )
        return res.scalars().all()

    def add(self, entry: LeaderboardEntry) -> LeaderboardEntry:
        self.db.add(entry)
        return entry

    async def flush(self) -> None:
        await self.db.flush()

    async def recalculate_ranks(
        self, leaderboard_id: uuid.UUID, sort_field: str, sort_order: str
    ) -> None:
        direction = _SORT_DIRECTIONS.get(sort_order, "DESC")

        await self.db.execute(
            text(
                f"""
            WITH ranked AS (
                SELECT
                    id,
                    RANK() OVER (
                        ORDER BY
                            (values->:sort_field)::numeric {direction} NULLS LAST,
                            created_at ASC
                    ) as new_rank
                FROM entries
                WHERE leaderboard_id = :lb_id
            )
            UPDATE entries
            SET rank = ranked.new_rank
            FROM ranked
            WHERE entries.id = ranked.id
            """
            ),
            {
                "sort_field": sort_field,
                "lb_id": leaderboard_id,
            },
        )
