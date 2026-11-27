from collections.abc import Sequence

from fastapi import APIRouter

from src.api.dependencies import AuthDep, LBTopQueryDep, LeaderboardServiceDep
from src.api.mappers import (
    entry_data_sequence_to_response,
    entry_data_to_response,
    entry_submit_to_dto,
    leaderboard_create_to_dto,
    leaderboard_data_to_response,
    leaderboard_page_to_response,
    leaderboard_update_to_dto,
)
from src.api.schemas.entry import EntryResponse, EntrySubmit
from src.api.schemas.leaderboard import (
    LeaderboardCreate,
    LeaderboardListResponse,
    LeaderboardResponse,
    LeaderboardUpdate,
)

lb_router = APIRouter(prefix="/leaderboards", tags=["leaderboards"])


@lb_router.post("/", response_model=LeaderboardResponse)
async def create_leaderboard_route(
    lb_data: LeaderboardCreate,
    current_user: AuthDep,
    service: LeaderboardServiceDep,
) -> LeaderboardResponse:
    leaderboard = await service.create_leaderboard(
        data=leaderboard_create_to_dto(lb_data), owner_id=current_user.id
    )
    return leaderboard_data_to_response(leaderboard)


@lb_router.get("/", response_model=LeaderboardListResponse)
async def get_all_leaderboards_route(
    service: LeaderboardServiceDep,
    limit: int = 10,
    offset: int = 0,
) -> LeaderboardListResponse:
    page = await service.get_all_leaderboards(limit=limit, offset=offset)
    return leaderboard_page_to_response(page, limit=limit, offset=offset)


@lb_router.put("/{slug}", response_model=LeaderboardResponse)
async def update_leaderboard_route(
    slug: str,
    update_data: LeaderboardUpdate,
    current_user: AuthDep,
    service: LeaderboardServiceDep,
) -> LeaderboardResponse:
    leaderboard = await service.update_leaderboard(
        slug=slug,
        owner_id=current_user.id,
        data=leaderboard_update_to_dto(update_data),
    )
    return leaderboard_data_to_response(leaderboard)


@lb_router.get("/{slug}", response_model=LeaderboardResponse)
async def get_leaderboard_by_slug(
    slug: str,
    service: LeaderboardServiceDep,
) -> LeaderboardResponse:
    return leaderboard_data_to_response(await service.get_by_slug(slug))


@lb_router.post("/{slug}/submit", response_model=EntryResponse)
async def submit_record(
    slug: str,
    entry_data: EntrySubmit,
    current_user: AuthDep,
    service: LeaderboardServiceDep,
) -> EntryResponse:
    entry = await service.submit_entry(
        slug=slug, data=entry_submit_to_dto(entry_data)
    )
    return entry_data_to_response(entry)


@lb_router.get("/{slug}/top", response_model=Sequence[EntryResponse])
async def get_leaderboard_top(
    slug: str,
    query: LBTopQueryDep,
    service: LeaderboardServiceDep,
) -> Sequence[EntryResponse]:
    offset = (query.page - 1) * query.limit
    entries = await service.get_top_entries(slug=slug, limit=query.limit, offset=offset)
    return entry_data_sequence_to_response(entries)


@lb_router.get("/{slug}/player/{player_id}", response_model=EntryResponse)
async def get_player_by_id(
    slug: str,
    player_id: str,
    service: LeaderboardServiceDep,
) -> EntryResponse:
    return entry_data_to_response(
        await service.get_player_entry(slug=slug, player_id=player_id)
    )


@lb_router.delete("/{slug}")
async def delete_leaderboard_route(
    slug: str,
    current_user: AuthDep,
    service: LeaderboardServiceDep,
) -> dict[str, bool]:
    await service.delete_leaderboard(slug, current_user.id)
    return {"status": True}
