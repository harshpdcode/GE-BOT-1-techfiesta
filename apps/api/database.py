"""SQLAlchemy engine and session helpers (SQLite locally, PostgreSQL in deployment)."""

from __future__ import annotations

from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from apps.api.config import get_settings


class Base(DeclarativeBase):
    pass


def make_engine(database_url: str | None = None):
    url = database_url or get_settings().database_url
    # SQLAlchemy needs an explicit driver for Supabase/Render PostgreSQL URLs.
    # Keep local SQLite behavior unchanged, and accept Supabase's standard URI.
    if url.startswith("postgres://"):
        url = "postgresql+psycopg://" + url.removeprefix("postgres://")
    elif url.startswith("postgresql://"):
        url = "postgresql+psycopg://" + url.removeprefix("postgresql://")
    connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {"connect_timeout": 8}
    return create_engine(
        url,
        connect_args=connect_args,
        future=True,
        pool_pre_ping=True,
        pool_recycle=300,
        pool_timeout=10,
    )


_engine = make_engine()
SessionLocal = sessionmaker(bind=_engine, autoflush=False, autocommit=False, future=True)


def get_engine():
    return _engine


def configure_database(database_url: str) -> None:
    """Rebind global engine/sessionmaker in-place (used in tests or runtime reconfiguration)."""
    global _engine
    _engine = make_engine(database_url)
    SessionLocal.configure(bind=_engine)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
