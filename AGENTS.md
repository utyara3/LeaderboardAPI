# AGENTS.md

## Toolchain (verified from config, not README)
- Python **3.14 only**: `pyproject.toml` requires `>=3.14,<3.15`, `.python-version` is `3.14`, Dockerfile uses `python:3.14-slim`. README's "3.11+" badge is stale.
- Use `uv` for everything (`uv sync`, `uv run ...`); `uv.lock` is committed. direnv + `flake.nix` supply python314/uv and set `UV_PYTHON_PREFERENCE=only-system` plus `LD_LIBRARY_PATH` (gcc/zlib) for native builds — use `nix develop`/direnv if `uv` tries to download Python.
- The env template is **`.env-example`** (README's `.env.example` is the wrong name). `.env` is gitignored.
- No linter, formatter, typechecker, CI workflow, or pre-commit config exists here; `pytest` is the only configured verification step.
- Always run Python/pytest with `PYTHONDONTWRITEBYTECODE=1` (e.g., `PYTHONDONTWRITEBYTECODE=1 uv run pytest ...`) so `__pycache__` directories are never created.

## Running locally
- Docker: `docker compose up --build` → API :8000, Postgres :5433, Redis :6379. The container CMD runs `alembic upgrade head && uvicorn src.main:app --host 0.0.0.0 --port 8000`, so migrations apply automatically at startup.
- Outside Docker, export `.env` values into the process yourself: `src/core/config.py` points pydantic-settings' `env_file` at `src/.env` (nonexistent), so **process env** is the real settings source. Docker injects it via `env_file: .env`; `tests/conftest.py` loads root `.env` via `dotenv`. For host-local runs, `DATABASE_HOST=db` must become `localhost` (dev Postgres is exposed on host port `5433`).
- Alembic online mode ignores `sqlalchemy.url` in `alembic.ini`: `alembic/env.py` builds the URL from `DATABASE_URL` or `DATABASE_*` env vars, and falls back to offline mode when `DATABASE_HOST` is unset.
- `frontend/` is plain HTML/JS served by FastAPI (`/`, `/login`, `/leaderboard/{slug}`, `/static`); no frontend build step.

## Tests
- Start the dedicated test Postgres first: `docker compose --profile test up -d db_test`. That service is behind the `test` profile, so plain `docker compose up` does **not** start it. It uses host port `5434` with credentials hardcoded in `tests/conftest.py` (`test_user` / `test_pass` / `test_leaderboard_db`); the test URL does not come from `.env`.
- Commands: `uv run pytest tests/ -v`; coverage: `uv run pytest tests/ -v --cov=src --cov-report=term-missing`; one test: `uv run pytest tests/test_auth.py::test_login_wrong_password -v`.
- `pytest.ini` sets `asyncio_mode = auto`, so plain `async def test_*` works without markers (the `pytestmark` in `test_leaderboards.py` is redundant).
- `tests/conftest.py` clears `app.user_middleware` (Redis rate limiter disabled), overrides `get_db` with a `NullPool` engine, and creates/drops tables via `Base.metadata.create_all`/`drop_all` in a session-scoped fixture. Tests therefore do **not** exercise Alembic migrations, Redis, or rate limiting — check those manually in Docker.
- One test database is shared for the whole session with no per-test rollback; use unique slugs/usernames in new tests. The `auth_headers` fixture re-registers `testuser` every time, ignores a duplicate-registration 400, and just logs in.
- Linter/formatter: `uv run ruff check src/` (always run after edits; do not use inline `Depends()` in route parameters due to B008, use `Annotated` type aliases from `src/api/dependencies.py`).

## API quirks
- `/auth/login` takes OAuth2 **form** data; `/auth/refresh` and `/auth/logout` take `refresh_token` as a **query parameter**, not a JSON body. Unknown user → 401, wrong password → 400 (deliberate: don't reveal whether an account exists).
- Rate limiting is Redis-backed middleware keyed by client IP + method + path; `/static`, `/docs`, `/openapi.json` are exempt.

## Architecture & Layer Rules
- Strict dependency flow: `api -> services -> repositories -> models / core`.
- `src/api/` (`auth.py`, `leaderboards.py`, `dependencies.py`, `exception_handlers.py`, `mappers.py`, `schemas/`): thin HTTP layer, `Annotated` DI aliases, Pydantic request/response schemas, DTO mapping, domain-to-HTTP exception mapping. No SQLAlchemy queries or `commit()`.
- `src/services/` (`auth_service.py`, `leaderboard_service.py`, `dto.py`): pure business logic operating on dataclass DTOs and domain exceptions (`src/core/exceptions.py`), explicit `await self.db.commit()`. Zero FastAPI/HTTP imports.
- `src/repositories/` (`user.py`, `refresh_token.py`, `leaderboard.py`, `entry.py`): all SQLAlchemy `select`/`text`/`flush` queries; return ORM models.
- `src/auth/utils.py`: pure password hashing and JWT helpers.
