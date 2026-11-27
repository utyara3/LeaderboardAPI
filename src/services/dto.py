"""Domain-level data transferred across the service boundary.

These objects intentionally know nothing about HTTP: no status codes, no
response envelopes, no framework-specific validation. The HTTP layer maps
its request schemas to the input DTOs and the output DTOs back to responses.
"""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True, slots=True)
class UserData:
    id: uuid.UUID
    email: str
    username: str
    created_at: datetime


@dataclass(frozen=True, slots=True)
class RegisterUserData:
    email: str
    username: str
    password: str


@dataclass(frozen=True, slots=True)
class TokenPair:
    access_token: str
    refresh_token: str
    user: UserData | None = None


@dataclass(frozen=True, slots=True)
class LeaderboardData:
    id: uuid.UUID
    slug: str
    name: str
    owner_id: uuid.UUID
    fields_schema: dict
    sort_field: str
    sort_order: str
    created_at: datetime


@dataclass(frozen=True, slots=True)
class CreateLeaderboardData:
    slug: str
    name: str
    fields_schema: dict[str, dict]
    sort_field: str
    sort_order: str


@dataclass(frozen=True, slots=True)
class UpdateLeaderboardData:
    name: str | None = None
    fields_schema: dict | None = None
    sort_field: str | None = None
    sort_order: str | None = None


@dataclass(frozen=True, slots=True)
class LeaderboardPage:
    items: Sequence[LeaderboardData]
    total: int


@dataclass(frozen=True, slots=True)
class EntryData:
    id: uuid.UUID
    leaderboard_id: uuid.UUID
    player_id: str
    values: dict
    rank: int | None
    created_at: datetime


@dataclass(frozen=True, slots=True)
class SubmitEntryData:
    player_id: str
    values: dict


__all__ = [
    "CreateLeaderboardData",
    "EntryData",
    "LeaderboardData",
    "LeaderboardPage",
    "RegisterUserData",
    "SubmitEntryData",
    "TokenPair",
    "UpdateLeaderboardData",
    "UserData",
]
