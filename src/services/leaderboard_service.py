import uuid
from collections.abc import Sequence
from dataclasses import asdict

from sqlalchemy.ext.asyncio import AsyncSession

from src.core.exceptions import (
    DuplicateResourceError,
    EntityNotFoundError,
    ForbiddenError,
    InvalidOwnerError,
    ValidationError,
)
from src.models import Leaderboard, LeaderboardEntry
from src.repositories import EntryRepository, LeaderboardRepository, UserRepository
from src.services.dto import (
    CreateLeaderboardData,
    EntryData,
    LeaderboardData,
    LeaderboardPage,
    SubmitEntryData,
    UpdateLeaderboardData,
)

NUMERIC_FIELD_TYPES = frozenset({"integer", "number"})


def validate_sort_field(fields_schema: dict, sort_field: str) -> None:
    """A sort field must exist in the schema and be numeric for ranking."""
    field_schema = fields_schema.get(sort_field)
    if not isinstance(field_schema, dict):
        raise ValidationError(f"Sort field '{sort_field}' must be in fields_schema")
    if field_schema.get("type") not in NUMERIC_FIELD_TYPES:
        raise ValidationError(
            f"Sort field '{sort_field}' must have a numeric type (integer or number)"
        )


def validate_values(values: dict, fields_schema: dict) -> None:
    for field_name, field_type in fields_schema.items():
        if field_name in values:
            expected_type = field_type.get("type")
            actual_value = values[field_name]

            if expected_type == "integer":
                if not isinstance(actual_value, (int)) or isinstance(
                    actual_value, bool
                ):
                    raise ValidationError(f"Field '{field_name}' must be integer")

            elif expected_type == "number":
                if not isinstance(actual_value, (int, float)) or isinstance(
                    actual_value, bool
                ):
                    raise ValidationError(f"Field '{field_name}' must be number")

            elif expected_type == "string" and not isinstance(actual_value, str):
                raise ValidationError(f"Field '{field_name}' must be string")


class LeaderboardService:
    def __init__(
        self,
        db: AsyncSession,
        users: UserRepository,
        leaderboards: LeaderboardRepository,
        entries: EntryRepository,
    ) -> None:
        self.db = db
        self.users = users
        self.leaderboards = leaderboards
        self.entries = entries

    @staticmethod
    def _to_leaderboard_data(leaderboard: Leaderboard) -> LeaderboardData:
        return LeaderboardData(
            id=leaderboard.id,
            slug=leaderboard.slug,
            name=leaderboard.name,
            owner_id=leaderboard.owner_id,
            fields_schema=leaderboard.fields_schema,
            sort_field=leaderboard.sort_field,
            sort_order=leaderboard.sort_order,
            created_at=leaderboard.created_at,
        )

    @staticmethod
    def _to_entry_data(entry: LeaderboardEntry) -> EntryData:
        return EntryData(
            id=entry.id,
            leaderboard_id=entry.leaderboard_id,
            player_id=entry.player_id,
            values=entry.values,
            rank=entry.rank,
            created_at=entry.created_at,
        )

    async def _get_leaderboard(self, slug: str, detail: str) -> Leaderboard:
        lb = await self.leaderboards.get_by_slug(slug)
        if lb is None:
            raise EntityNotFoundError(detail)
        return lb

    async def create_leaderboard(
        self, data: CreateLeaderboardData, owner_id: uuid.UUID
    ) -> LeaderboardData:
        validate_sort_field(data.fields_schema, data.sort_field)

        if await self.leaderboards.get_by_slug(data.slug):
            raise DuplicateResourceError("Slug is already exists.")

        if await self.users.get_by_id(owner_id) is None:
            raise InvalidOwnerError("User is not exists.")

        leaderboard = self.leaderboards.add(
            Leaderboard(
                slug=data.slug,
                name=data.name,
                owner_id=owner_id,
                fields_schema=data.fields_schema,
                sort_field=data.sort_field,
                sort_order=data.sort_order,
            )
        )
        await self.db.commit()
        await self.db.refresh(leaderboard)

        return self._to_leaderboard_data(leaderboard)

    async def submit_entry(self, slug: str, data: SubmitEntryData) -> EntryData:
        lb = await self._get_leaderboard(slug, f"Leaderboard {slug} not found.")
        values = data.values

        if lb.sort_field not in values:
            raise ValidationError(f"Required field '{lb.sort_field}' is missing")

        validate_values(values, lb.fields_schema)

        user_entry = await self.entries.get_by_player(lb.id, data.player_id)

        if user_entry:
            current_score = user_entry.values.get(lb.sort_field)
            new_score = values[lb.sort_field]

            # An old entry may lack the current sort field after the owner
            # changed it. There is nothing to compare against in that case,
            # so the new submission becomes the player's baseline.
            if current_score is not None:
                if lb.sort_order == "asc":
                    if new_score >= current_score:
                        return self._to_entry_data(user_entry)

                else:
                    if new_score <= current_score:
                        return self._to_entry_data(user_entry)

            user_entry.values = values

        else:
            user_entry = self.entries.add(
                LeaderboardEntry(
                    leaderboard_id=lb.id,
                    player_id=data.player_id,
                    values=values,
                    rank=None,
                )
            )

        await self.entries.flush()
        await self.entries.recalculate_ranks(
            leaderboard_id=lb.id,
            sort_field=lb.sort_field,
            sort_order=lb.sort_order,
        )

        await self.db.commit()
        await self.db.refresh(user_entry)

        return self._to_entry_data(user_entry)

    async def get_top_entries(
        self, slug: str, limit: int, offset: int
    ) -> Sequence[EntryData]:
        lb = await self._get_leaderboard(slug, f"Leaderboard {slug} not found")

        entries = await self.entries.list_top(lb.id, limit, offset)
        return [self._to_entry_data(entry) for entry in entries]

    async def get_player_entry(self, slug: str, player_id: str) -> EntryData:
        lb = await self._get_leaderboard(slug, f"Leaderboard {slug} not found")

        entry = await self.entries.get_by_player(lb.id, player_id)
        if entry is None:
            raise EntityNotFoundError(f"Player {player_id} entry not found")

        return self._to_entry_data(entry)

    async def get_all_leaderboards(
        self, limit: int = 10, offset: int = 0
    ) -> LeaderboardPage:
        leaderboards = await self.leaderboards.list(limit, offset)
        total = await self.leaderboards.count()

        return LeaderboardPage(
            items=[self._to_leaderboard_data(lb) for lb in leaderboards],
            total=total,
        )

    async def get_by_slug(self, slug: str) -> LeaderboardData:
        lb = await self._get_leaderboard(slug, f"Leaderboard {slug} not found")
        return self._to_leaderboard_data(lb)

    async def update_leaderboard(
        self, slug: str, owner_id: uuid.UUID, data: UpdateLeaderboardData
    ) -> LeaderboardData:
        updates = {
            field: value for field, value in asdict(data).items() if value is not None
        }
        lb = await self._get_leaderboard(slug, f"Leaderboard {slug} not found")

        if lb.owner_id != owner_id:
            raise ForbiddenError()

        # Validate the resulting configuration, not the old one: a single
        # request may replace both the schema and the sort field at once.
        effective_schema = updates.get("fields_schema")
        if effective_schema is None:
            effective_schema = lb.fields_schema
        effective_sort_field = updates.get("sort_field")
        if effective_sort_field is None:
            effective_sort_field = lb.sort_field

        validate_sort_field(effective_schema, effective_sort_field)

        for field, value in updates.items():
            setattr(lb, field, value)

        need_recalc = "sort_field" in updates or "sort_order" in updates

        if need_recalc:
            await self.entries.recalculate_ranks(
                leaderboard_id=lb.id,
                sort_field=updates.get("sort_field") or lb.sort_field,
                sort_order=updates.get("sort_order") or lb.sort_order,
            )

        await self.leaderboards.save(lb)
        await self.db.commit()
        await self.db.refresh(lb)

        return self._to_leaderboard_data(lb)

    async def delete_leaderboard(self, slug: str, owner_id: uuid.UUID) -> None:
        lb = await self._get_leaderboard(slug, f"Leaderboard {slug} not found")

        if lb.owner_id != owner_id:
            raise ForbiddenError()

        await self.leaderboards.delete(lb)
        await self.db.commit()
