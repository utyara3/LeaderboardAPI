import uuid
from collections.abc import Sequence

from sqlalchemy.ext.asyncio import AsyncSession

from src.core.exceptions import (
    DuplicateResourceError,
    EntityNotFoundError,
    ForbiddenError,
    ValidationError,
)
from src.models import Leaderboard, LeaderboardEntry
from src.repositories import EntryRepository, LeaderboardRepository, UserRepository
from src.schemas.entry import EntryResponse
from src.schemas.leaderboard import LeaderboardResponse, LeaderboardUpdate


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

    async def _get_leaderboard(self, slug: str, detail: str) -> Leaderboard:
        lb = await self.leaderboards.get_by_slug(slug)
        if lb is None:
            raise EntityNotFoundError(detail)
        return lb

    async def create_leaderboard(
        self,
        slug: str,
        name: str,
        owner_id: uuid.UUID,
        fields_schema: dict,
        sort_field: str,
        sort_order: str,
    ) -> LeaderboardResponse:
        if sort_field not in fields_schema:
            raise ValidationError(
                f"Sort field '{sort_field}' must be in fields_schema"
            )

        if await self.leaderboards.get_by_slug(slug):
            raise DuplicateResourceError("Slug is already exists.")

        if await self.users.get_by_id(owner_id) is None:
            raise EntityNotFoundError("User is not exists.", status_code=400)

        leaderboard = self.leaderboards.add(
            Leaderboard(
                slug=slug,
                name=name,
                owner_id=owner_id,
                fields_schema=fields_schema,
                sort_field=sort_field,
                sort_order=sort_order,
            )
        )
        await self.db.commit()
        await self.db.refresh(leaderboard)

        return LeaderboardResponse.model_validate(leaderboard)

    async def submit_entry(
        self, slug: str, player_id: str, values: dict
    ) -> EntryResponse:
        lb = await self._get_leaderboard(slug, f"Leaderboard {slug} not found.")

        if lb.sort_field not in values:
            raise ValidationError(f"Required field '{lb.sort_field}' is missing")

        validate_values(values, lb.fields_schema)

        user_entry = await self.entries.get_by_player(lb.id, player_id)

        if user_entry:
            current_score = user_entry.values.get(lb.sort_field)
            new_score = values.get(lb.sort_field)

            if current_score is None or new_score is None:
                raise ValidationError(
                    f"No value was found in the '{lb.sort_field}' "
                    + f"field of the {'user record' if current_score is None else 'new record'}",
                )

            if lb.sort_order == "asc":
                if new_score >= current_score:
                    return EntryResponse.model_validate(user_entry)

            else:
                if new_score <= current_score:
                    return EntryResponse.model_validate(user_entry)

            user_entry.values = values

        else:
            user_entry = self.entries.add(
                LeaderboardEntry(
                    leaderboard_id=lb.id,
                    player_id=player_id,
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

        return EntryResponse.model_validate(user_entry)

    async def get_top_entries(
        self, slug: str, limit: int, offset: int
    ) -> Sequence[EntryResponse]:
        lb = await self._get_leaderboard(slug, f"Leaderboard {slug} not found")

        entries = await self.entries.list_top(lb.id, limit, offset)
        return [EntryResponse.model_validate(entry) for entry in entries]

    async def get_player_entry(self, slug: str, player_id: str) -> EntryResponse:
        lb = await self._get_leaderboard(slug, f"Leaderboard {slug} not found")

        entry = await self.entries.get_by_player(lb.id, player_id)
        if entry is None:
            raise EntityNotFoundError(f"Player {player_id} entry not found")

        return EntryResponse.model_validate(entry)

    async def get_all_leaderboards(
        self, limit: int = 10, offset: int = 0
    ) -> tuple[Sequence[LeaderboardResponse], int]:
        leaderboards = await self.leaderboards.list(limit, offset)
        total = await self.leaderboards.count()

        return [LeaderboardResponse.model_validate(lb) for lb in leaderboards], total

    async def get_by_slug(self, slug: str) -> LeaderboardResponse:
        lb = await self._get_leaderboard(slug, f"Leaderboard {slug} not found")
        return LeaderboardResponse.model_validate(lb)

    async def update_leaderboard(
        self, slug: str, owner_id: uuid.UUID, update_data: LeaderboardUpdate
    ) -> LeaderboardResponse:
        data = update_data.model_dump(exclude_none=True)
        lb = await self._get_leaderboard(slug, f"Leaderboard {slug} not found")

        if lb.owner_id != owner_id:
            raise ForbiddenError()

        new_sort_field = data.get("sort_field", None)
        if new_sort_field is not None:
            current_schema = lb.fields_schema
            if new_sort_field not in current_schema:
                raise ValidationError(
                    f"sort_field '{new_sort_field}' must be in fields_schema"
                )

        new_fields_schema = data.get("fields_schema", None)
        if new_fields_schema is not None:
            current_sort_field = lb.sort_field
            if current_sort_field not in new_fields_schema:
                raise ValidationError(
                    f"fields_schema must contain current sort_field '{current_sort_field}'"
                )

        if (
            new_fields_schema is not None
            and new_sort_field is not None
            and new_sort_field not in new_fields_schema
        ):
            raise ValidationError(
                f"new sort_field '{new_sort_field}' must be in new fields_schema"
            )

        for field, value in data.items():
            if value is not None:
                setattr(lb, field, value)

        need_recalc = (data.get("sort_field", None) is not None) or (
            data.get("sort_order", None) is not None
        )

        if need_recalc:
            await self.entries.recalculate_ranks(
                leaderboard_id=lb.id,
                sort_field=data.get("sort_field") or lb.sort_field,
                sort_order=data.get("sort_order") or lb.sort_order,
            )

        await self.leaderboards.save(lb)
        await self.db.commit()
        await self.db.refresh(lb)

        return LeaderboardResponse.model_validate(lb)

    async def delete_leaderboard(self, slug: str, owner_id: uuid.UUID) -> bool:
        lb = await self._get_leaderboard(slug, f"Leaderboard {slug} not found")

        if lb.owner_id != owner_id:
            raise ForbiddenError()

        await self.leaderboards.delete(lb)
        await self.db.commit()

        return True
