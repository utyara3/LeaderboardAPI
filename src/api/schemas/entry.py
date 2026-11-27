import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class EntrySubmit(BaseModel):
    player_id: str = Field(..., min_length=1, max_length=100)
    values: dict


class EntryResponse(BaseModel):
    id: uuid.UUID
    leaderboard_id: uuid.UUID
    player_id: str
    values: dict[str, Any]
    rank: int | None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
