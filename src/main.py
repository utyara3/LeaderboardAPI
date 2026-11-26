from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.auth import auth_router
from src.api.exception_handlers import register_exception_handlers
from src.api.leaderboards import lb_router
from src.core.database import get_db
from src.core.redis import redis
from src.middleware.rate_limiter import RateLimitMiddleware

app = FastAPI()

register_exception_handlers(app)

app.include_router(auth_router)
app.include_router(lb_router)

app.add_middleware(RateLimitMiddleware, redis=redis)

frontend_directory = Path(__file__).parent.parent / "frontend"
app.mount("/static", StaticFiles(directory=frontend_directory), name="static")


@app.get("/")
async def root():
    return FileResponse(f"{frontend_directory}/index.html")


@app.get("/login")
async def login():
    return FileResponse(f"{frontend_directory}/login.html")


@app.get("/leaderboard/{slug}")
async def leaderboard_page(slug: str):
    return FileResponse(f"{frontend_directory}/leaderboard.html")


@app.get("/health")
async def health(db: Annotated[AsyncSession, Depends(get_db)]):
    res = await db.execute(text("SELECT 1"))

    return {"status": "healthy", "database": "connected", "result": res.scalar()}
