from fastapi import APIRouter

from src.api.dependencies import AuthDep, LBTopQueryDep, LeaderboardServiceDep
from src.schemas.entry import EntryResponse, EntrySubmit
from src.schemas.leaderboard import (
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
    return await service.create_leaderboard(
        slug=lb_data.slug,
        name=lb_data.name,
        owner_id=current_user.id,
        fields_schema=lb_data.fields_schema,
        sort_field=lb_data.sort_field,
        sort_order=lb_data.sort_order,
    )


@lb_router.get("/", response_model=LeaderboardListResponse)
async def get_all_leaderboards_route(
    service: LeaderboardServiceDep,
    limit: int = 10,
    offset: int = 0,
) -> LeaderboardListResponse:
    leaderboards, total = await service.get_all_leaderboards(
        limit=limit, offset=offset
    )

    return LeaderboardListResponse(
        items=leaderboards,
        total=total,
        limit=limit,
        offset=offset,
    )


@lb_router.put("/{slug}", response_model=LeaderboardResponse)
async def update_leaderboard_route(
    slug: str,
    update_data: LeaderboardUpdate,
    current_user: AuthDep,
    service: LeaderboardServiceDep,
) -> LeaderboardResponse:
    return await service.update_leaderboard(
        slug=slug, owner_id=current_user.id, update_data=update_data
    )


@lb_router.get("/{slug}", response_model=LeaderboardResponse)
async def get_leaderboard_by_slug(
    slug: str,
    service: LeaderboardServiceDep,
) -> LeaderboardResponse:
    return await service.get_by_slug(slug)


@lb_router.post("/{slug}/submit", response_model=EntryResponse)
async def submit_record(
    slug: str,
    entry_data: EntrySubmit,
    current_user: AuthDep,
    service: LeaderboardServiceDep,
) -> EntryResponse:
    return await service.submit_entry(
        slug=slug,
        player_id=entry_data.player_id,
        values=entry_data.values,
    )


@lb_router.get("/{slug}/top", response_model=list[EntryResponse])
async def get_leaderboard_top(
    slug: str,
    query: LBTopQueryDep,
    service: LeaderboardServiceDep,
) -> list[EntryResponse]:
    offset = (query.page - 1) * query.limit
    return await service.get_top_entries(
        slug=slug, limit=query.limit, offset=offset
    )


@lb_router.get("/{slug}/player/{player_id}", response_model=EntryResponse)
async def get_player_by_id(
    slug: str,
    player_id: str,
    service: LeaderboardServiceDep,
) -> EntryResponse:
    return await service.get_player_entry(slug=slug, player_id=player_id)


@lb_router.delete("/{slug}")
async def delete_leaderboard_route(
    slug: str,
    current_user: AuthDep,
    service: LeaderboardServiceDep,
) -> dict:
    return {"status": await service.delete_leaderboard(slug, current_user.id)}
