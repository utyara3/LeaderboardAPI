from typing import Annotated

from fastapi import Depends
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.mappers import user_data_to_response
from src.api.schemas.query import LeaderboardTopQuery
from src.api.schemas.user import UserResponse
from src.core.database import get_db
from src.repositories import (
    EntryRepository,
    LeaderboardRepository,
    RefreshTokenRepository,
    UserRepository,
)
from src.services import AuthService, LeaderboardService

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login")


type DBDep = Annotated[AsyncSession, Depends(get_db)]


def get_auth_service(db: DBDep) -> AuthService:
    return AuthService(
        db=db,
        users=UserRepository(db),
        refresh_tokens=RefreshTokenRepository(db),
    )


type AuthServiceDep = Annotated[AuthService, Depends(get_auth_service)]


def get_leaderboard_service(db: DBDep) -> LeaderboardService:
    return LeaderboardService(
        db=db,
        users=UserRepository(db),
        leaderboards=LeaderboardRepository(db),
        entries=EntryRepository(db),
    )


type LeaderboardServiceDep = Annotated[
    LeaderboardService, Depends(get_leaderboard_service)
]


async def get_current_user(
    token: Annotated[str, Depends(oauth2_scheme)],
    service: AuthServiceDep,
) -> UserResponse:
    return user_data_to_response(await service.get_current_user(token))


type AuthDep = Annotated[UserResponse, Depends(get_current_user)]
type LBTopQueryDep = Annotated[LeaderboardTopQuery, Depends()]
type OAuth2PasswordRequestFormDep = Annotated[OAuth2PasswordRequestForm, Depends()]
