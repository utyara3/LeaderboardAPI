"""The only place where service DTOs are translated to/from HTTP schemas."""

from collections.abc import Sequence

from src.api.schemas.entry import EntryResponse, EntrySubmit
from src.api.schemas.leaderboard import (
    LeaderboardCreate,
    LeaderboardListResponse,
    LeaderboardResponse,
    LeaderboardUpdate,
)
from src.api.schemas.user import TokenResponse, UserCreate, UserResponse
from src.services.dto import (
    CreateLeaderboardData,
    EntryData,
    LeaderboardData,
    LeaderboardPage,
    RegisterUserData,
    SubmitEntryData,
    TokenPair,
    UpdateLeaderboardData,
    UserData,
)


def user_create_to_dto(schema: UserCreate) -> RegisterUserData:
    return RegisterUserData(
        email=schema.email,
        username=schema.username,
        password=schema.password,
    )


def user_data_to_response(dto: UserData) -> UserResponse:
    return UserResponse(
        id=dto.id,
        email=dto.email,
        username=dto.username,
        created_at=dto.created_at,
    )


def token_pair_to_response(dto: TokenPair) -> TokenResponse:
    return TokenResponse(
        access_token=dto.access_token,
        refresh_token=dto.refresh_token,
        user=user_data_to_response(dto.user) if dto.user is not None else None,
    )


def leaderboard_create_to_dto(schema: LeaderboardCreate) -> CreateLeaderboardData:
    return CreateLeaderboardData(
        slug=schema.slug,
        name=schema.name,
        fields_schema=schema.fields_schema,
        sort_field=schema.sort_field,
        sort_order=schema.sort_order,
    )


def leaderboard_update_to_dto(schema: LeaderboardUpdate) -> UpdateLeaderboardData:
    return UpdateLeaderboardData(
        name=schema.name,
        fields_schema=schema.fields_schema,
        sort_field=schema.sort_field,
        sort_order=schema.sort_order,
    )


def leaderboard_data_to_response(dto: LeaderboardData) -> LeaderboardResponse:
    return LeaderboardResponse(
        id=dto.id,
        slug=dto.slug,
        name=dto.name,
        owner_id=dto.owner_id,
        fields_schema=dto.fields_schema,
        sort_field=dto.sort_field,
        sort_order=dto.sort_order,
        created_at=dto.created_at,
    )


def leaderboard_page_to_response(
    page: LeaderboardPage, *, limit: int, offset: int
) -> LeaderboardListResponse:
    return LeaderboardListResponse(
        items=[leaderboard_data_to_response(item) for item in page.items],
        total=page.total,
        limit=limit,
        offset=offset,
    )


def entry_submit_to_dto(schema: EntrySubmit) -> SubmitEntryData:
    return SubmitEntryData(player_id=schema.player_id, values=schema.values)


def entry_data_to_response(dto: EntryData) -> EntryResponse:
    return EntryResponse(
        id=dto.id,
        leaderboard_id=dto.leaderboard_id,
        player_id=dto.player_id,
        values=dto.values,
        rank=dto.rank,
        created_at=dto.created_at,
    )


def entry_data_sequence_to_response(
    entries: Sequence[EntryData],
) -> Sequence[EntryResponse]:
    return [entry_data_to_response(entry) for entry in entries]
