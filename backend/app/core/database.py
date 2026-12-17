"""SQLAlchemy 2.0 engine, session factory, and explicit SQL health helpers.

FolhaLab keeps SQL transparent: SQLAlchemy 2.0 is used for connection pooling,
session lifecycle, and schema metadata, while critical queries remain explicit
and easy to inspect directly in PostgreSQL / DBeaver.
"""

from collections.abc import Generator
from dataclasses import dataclass
from datetime import datetime
from functools import lru_cache

from sqlalchemy import Engine, MetaData, create_engine, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import Settings, get_settings

# Deterministic PostgreSQL constraint naming convention for Alembic & DBA clarity
NAMING_CONVENTION: dict[str, str] = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    """Shared declarative base with explicit PostgreSQL constraint naming."""

    metadata = MetaData(naming_convention=NAMING_CONVENTION)


@dataclass(frozen=True)
class DatabaseHealthResult:
    """Structured result of an explicit PostgreSQL health query."""

    connected: bool
    database_target: str
    database_name: str | None = None
    postgres_version: str | None = None
    server_time: datetime | None = None
    error: str | None = None


def build_engine(settings: Settings) -> Engine:
    """Create a configured SQLAlchemy 2.0 engine for PostgreSQL (local or Neon)."""
    return create_engine(
        settings.active_database_url,
        pool_pre_ping=True,
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
        pool_recycle=settings.db_pool_recycle,
        echo=settings.db_echo,
    )


@lru_cache(maxsize=1)
def get_engine() -> Engine:
    """Return a lazily initialized engine so config/unit tests work without a live DB."""
    return build_engine(get_settings())


def get_session_factory() -> sessionmaker[Session]:
    """Return a SQLAlchemy 2.0 sessionmaker bound to the active engine."""
    return sessionmaker(
        bind=get_engine(),
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )


def get_db_session() -> Generator[Session, None, None]:
    """FastAPI dependency providing a transactional database session per request."""
    session_factory = get_session_factory()
    session = session_factory()
    try:
        yield session
    finally:
        session.close()


# Explicit SQL query documented for PostgreSQL diagnostics
SQL_HEALTH_CHECK = text(
    """
    SELECT
        current_database() AS database_name,
        version() AS postgres_version,
        NOW() AS server_time
    """
)


def check_database_health(settings: Settings | None = None) -> DatabaseHealthResult:
    """Verify PostgreSQL connectivity using an explicit, read-only SQL query."""
    active_settings = settings or get_settings()
    try:
        engine = get_engine()
        with engine.connect() as connection:
            row = connection.execute(SQL_HEALTH_CHECK).mappings().one()
            return DatabaseHealthResult(
                connected=True,
                database_target=active_settings.database_target,
                database_name=str(row["database_name"]),
                postgres_version=str(row["postgres_version"]),
                server_time=row["server_time"],
            )
    except Exception as exc:
        # Never expose raw connection strings or credentials in API error payloads
        return DatabaseHealthResult(
            connected=False,
            database_target=active_settings.database_target,
            error=f"Database connection failed ({type(exc).__name__}).",
        )
