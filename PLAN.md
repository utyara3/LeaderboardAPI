# План рефакторинга: HTTP / Service / Repository

frontend и alembic намеренно не рассматриваются.

## Что есть сейчас (проблемы)

- **HTTP-слой делает запросы к БД напрямую**: `src/api/leaderboards.py` (`get_leaderboard_by_slug`, `submit_record`) и `src/api/auth.py` (register/login) выполняют `db.execute(select(...))`, коммитят, вызывают `hash_password`.
- **Service-слой — набор функций**, которые принимают `AsyncSession`, сами делают `select`, `commit`, `refresh` и бросают `fastapi.HTTPException`. Services зависят от FastAPI и SQLAlchemy.
- **Нет Repository**: SQL размазан по роутам и сервисам; `recalculate_ranks` с raw SQL живёт в сервисе.
- **Дублирование доступа к данным**: `select(Leaderboard).where(Leaderboard.slug == slug)` повторяется в 5+ местах; `get_current_user` продублирован в `src/auth/dependencies.py` и `src/api/dependencies.py`.
- **⚠️ Баг в незакоммиченном `src/api/dependencies.py`**: используются `select`, `HTTPException`, `status`, но они не импортированы — любой запрос с авторизацией упадёт с `NameError`. Файл — user work, трогать аккуратно.
- `src/api/__init__.py` реэкспортирует `auth_router` — при переносе зависимостей возникает цикл (`src.auth.__init__ → src.api.dependencies → src.api.__init__ → src.api.auth → ...`).

## Решения по упрощению (по просьбе)

- **UnitOfWork (`core/uow.py`) не делаем.** Транзакционность остаётся на уровне сервиса: сервис явно вызывает `commit()`, сессия одна на запрос.
- **Базового дженерик-репозитория (`repositories/base.py`) не делаем.** Каждый репозиторий — отдельный класс, который в `__init__` просто принимает `AsyncSession`.
- Сервисы создаются через `Depends` в `src/api/dependencies.py` **на основе общей сессии `DBDep`**. Композиция репозиторов происходит в провайдере зависимостей (composition root), сервисы получают уже готовые репозитории.

## Целевая архитектура

Направление зависимостей (строго в одну сторону):

```
main → api (роуты, DI, exception handlers) → services → repositories → models / core.database
              └──────────────→ schemas ←───────────────┘
```

Правила:
- `api`: только FastAPI + схемы + вызовы сервисов. **Никаких** `select`, `db.execute`, `model_validate`, импортов `src.models`.
- `services`: бизнес-правила, валидация, граница транзакции (`commit`). Запросы к БД — только через репозитории; доменные ошибки вместо `HTTPException`. `AsyncSession` используется только для `commit()/refresh()`, не для построения запросов.
- `repositories`: единственное место с SQLAlchemy `select`/`text`/`flush`. `__init__(self, db: AsyncSession)`. Возвращают ORM-объекты, не знают про HTTP и DTO.
- `auth/utils.py`: остаётся на месте (чистая криптография/JWT).

## Структура файлов

```
src/
  api/
    __init__.py            # сделать пустым (разорвать цикл)
    dependencies.py        # DBDep, AuthDep, провайдеры сервисов, query-депы; починить импорты
    exception_handlers.py  # доменные ошибки → HTTP-статусы/детали
    auth.py                # тонкие роуты
    leaderboards.py        # тонкие роуты
  services/
    __init__.py            # добавить (сейчас namespace package)
    auth_service.py        # AuthService(db, users, refresh_tokens)
    leaderboard_service.py # LeaderboardService(db, leaderboards, entries, users), validate_values
  repositories/
    __init__.py            # реэкспорт репозиториев
    user.py                # UserRepository(db): get_by_id / get_by_username / get_by_email / add
    refresh_token.py       # RefreshTokenRepository(db): list_active / add / revoke
    leaderboard.py         # LeaderboardRepository(db): get_by_slug / list / count / add / delete / save
    entry.py               # EntryRepository(db): get_by_player / list_top / add / recalculate_ranks
  core/
    exceptions.py          # доменные ошибки
    database.py            # engine, AsyncSessionLocal, Base, get_db — без изменений
  auth/
    utils.py               # без изменений
    dependencies.py        # удалить после переноса в api/dependencies.py
    __init__.py            # убрать реэкспорт get_current_user/oauth2_scheme
  schemas/                 # без изменений (опционально выделить TokenPair)
  models/                  # без изменений
```

Нет `core/uow.py`, нет `repositories/base.py`.

## Связывание зависимостей

`tests/conftest.py` переопределяет только `get_db`, поэтому `get_db` остаётся как есть — провайдеры сервисов строятся поверх той же сессии, и тесты работают без правок. FastAPI кэширует провайдеры в рамках запроса, поэтому все репозитории и сервисы запроса используют одну и ту же сессию.

```python
# src/api/dependencies.py
from sqlalchemy.ext.asyncio import AsyncSession
from src.core.database import get_db
from src.repositories import (
    EntryRepository, LeaderboardRepository, RefreshTokenRepository, UserRepository,
)
from src.services import AuthService, LeaderboardService

type DBDep = Annotated[AsyncSession, Depends(get_db)]

def get_auth_service(db: DBDep) -> AuthService:
    return AuthService(
        db=db,
        users=UserRepository(db),
        refresh_tokens=RefreshTokenRepository(db),
    )

def get_leaderboard_service(db: DBDep) -> LeaderboardService:
    return LeaderboardService(
        db=db,
        users=UserRepository(db),
        leaderboards=LeaderboardRepository(db),
        entries=EntryRepository(db),
    )

type AuthServiceDep = Annotated[AuthService, Depends(get_auth_service)]
type LeaderboardServiceDep = Annotated[LeaderboardService, Depends(get_leaderboard_service)]

async def get_current_user(
    token: str = Depends(oauth2_scheme),
    service: AuthServiceDep = ...,
) -> UserResponse:
    return service.get_current_user(token)  # доменная ошибка → exception handler

type AuthDep = Annotated[UserResponse, Depends(get_current_user)]
type LBTopQueryDep = Annotated[LeaderboardTopQuery, Depends()]
type OAuth2PasswordRequestFormDep = Annotated[OAuth2PasswordRequestForm, Depends()]
```

`AuthDep` меняется с ORM `User` на `UserResponse` DTO — HTTP-слой перестаёт зависеть от моделей.

Сервисы получают `db` **только** для `commit()`/`refresh()` после мутаций; все `select`/`text` живут в репозиториях. Альтернатива (если захотим вообще убрать `AsyncSession` из сервисов) — добавить `commit()` в каждый репозиторий или коммит в `get_db`, но это размывает границу транзакции и ломает совместимость с текущим `conftest.py`, поэтому не выбираем.

## Обработка ошибок

Services бросают доменные исключения; `api/exception_handlers.py` регистрируются в `main.py` и сохраняют **те же** статусы и `detail`:

| Доменная ошибка | Статус | Где сейчас |
|---|---|---|
| `DuplicateResourceError` | 400 | register (email/username), create_leaderboard (slug) |
| `InvalidCredentialsError` | 401 | логин, неизвестный юзер |
| `InvalidPasswordError` | 400 | неверный пароль (намеренная асимметрия) |
| `TokenError` | 401 | refresh с невалидным/просроченным токеном |
| `EntityNotFoundError` | 404 | лидерборд/юзер/entrant не найден |
| `ForbiddenError` | 403 | update/delete не владельцем |
| `ValidationError` | 400 | sort_field/fields_schema, типы значений |

## Порядок перехода (по шагам, с зелёными тестами после каждого)

1. Починить импорты в `src/api/dependencies.py`, сделать `src/api/__init__.py` пустым.
2. Добавить `core/exceptions.py` + `api/exception_handlers.py`, зарегистрировать в `main.py`.
3. Добавить репозитории с `__init__(self, db: AsyncSession)` — чистый перенос SQL без изменения поведения. `recalculate_ranks` переезжает в `EntryRepository`; направление сортировки брать из словаря `{"asc": "ASC", "desc": "DESC"}` вместо f-строки.
4. Переписать сервисы в классы (`AuthService`, `LeaderboardService`), принимающие сессию и репозитории; заменить `HTTPException` на доменные ошибки; оставить явный `commit()` в мутирующих методах.
5. Утоньшить роуты: убрать `db`, `select`, `hash_password`, `model_validate` — только вызов сервиса и возврат DTO.
6. Перевести `get_current_user` на `AuthService`, удалить `src/auth/dependencies.py`, почистить `src/auth/__init__.py`.
7. Проверка: `uv run pytest tests/ -v` + `--cov=src`, затем вручную в Docker (rate limiting и Alembic тестами не покрываются, см. `AGENTS.md`).

## Риски / за скобками

- Refresh/logout сканируют все активные токены и сверяют bcrypt в Python (bcrypt-хеш недетерминирован, `WHERE token_hash = ...` невозможен). Оставляем как есть; будущее улучшение — детерминированный `lookup_hash` + Alembic-миграция (вне рамок).
- `GET /leaderboards/` принимает сырые `limit`/`offset` без валидации — можно перевести на схему пагинации отдельным шагом (меняет контракт).
- `LeaderboardUpdate` имеет обязательные поля (`str | None` без дефолтов) — не менять, чтобы не сломать тесты.
- Явный `commit()` в сервисе означает, что при вызове одного сервиса из другого нужно следить, чтобы коммит не произошёл раньше времени — сейчас такого вложенного вызова нет (`register`/`login` вызывают `login_token`, который станет методом `AuthService`).
