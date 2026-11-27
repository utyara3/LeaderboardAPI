from fastapi import APIRouter

from src.api.dependencies import (
    AuthDep,
    AuthServiceDep,
    OAuth2PasswordRequestFormDep,
)
from src.api.mappers import (
    token_pair_to_response,
    user_create_to_dto,
)
from src.api.schemas.user import TokenResponse, UserCreate, UserResponse

auth_router = APIRouter(prefix="/auth", tags=["auth"])


@auth_router.post("/register", response_model=TokenResponse)
async def register(
    user_data: UserCreate,
    service: AuthServiceDep,
) -> TokenResponse:
    return token_pair_to_response(
        await service.register(user_create_to_dto(user_data))
    )


@auth_router.post("/login", response_model=TokenResponse)
async def login(
    form_data: OAuth2PasswordRequestFormDep,
    service: AuthServiceDep,
) -> TokenResponse:
    return token_pair_to_response(
        await service.login(form_data.username, form_data.password)
    )


@auth_router.post("/refresh", response_model=TokenResponse)
async def refresh_token(
    refresh_token: str,
    service: AuthServiceDep,
) -> TokenResponse:
    return token_pair_to_response(await service.refresh(refresh_token))


@auth_router.post("/logout")
async def logout_route(
    refresh_token: str,
    service: AuthServiceDep,
) -> dict[str, str]:
    await service.logout(refresh_token)
    return {"message": "Logged out successfully"}


@auth_router.get("/me", response_model=UserResponse)
async def get_me(
    current_user: AuthDep,
) -> UserResponse:
    return current_user
