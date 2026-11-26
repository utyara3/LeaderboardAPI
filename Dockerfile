# Stage 1: Building
FROM python:3.14-slim AS builder

# Copy compiled uv binaries from official docker image
COPY --from=ghcr.io/astral-sh/uv:0.13.9 /uv /uvx /bin/

WORKDIR /app

# Instantly compile .py to .pyc
# Copy from venv, without creating hardlinks
# Use python from image, don't download new
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON=3.14 \
    UV_PYTHON_DOWNLOADS=never

COPY pyproject.toml uv.lock .python-version ./

# Use cache-folder (BuildKit feature)
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-install-project --no-dev


# Stage 2: Runtime
FROM python:3.14-slim AS runtime

WORKDIR /app

# Create /home/appuser, set UID = 1000
RUN useradd -m -u 1000 appuser

# Copy extensions and project code
COPY --from=builder --chown=appuser:appuser /app/.venv /app/.venv
COPY --chown=appuser:appuser src/ ./src/
COPY --chown=appuser:appuser frontend/ ./frontend/
COPY --chown=appuser:appuser alembic/ ./alembic/
COPY --chown=appuser:appuser alembic.ini ./

# Add bin dir to PATH to use uvicorn and alembic without uv run
ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1

USER appuser

CMD ["sh", "-c", "alembic upgrade head && uvicorn src.main:app --host 0.0.0.0 --port 8000"]

