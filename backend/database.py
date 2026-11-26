"""
Database engine, session factory, and the declarative base for all ORM models.

Why a real database now: the previous design kept everything in plain Python
dicts (`agent/memory.py` for chat history, `backend/routers/resume.py` for the
parsed resume). Those die when the process restarts, and they can't be shared
across workers. Swapping in SQLAlchemy gives us durable, queryable storage
while keeping the code portable — `DATABASE_URL` in config.py can point at
SQLite today and Postgres tomorrow with no changes to the models.

The `get_db` generator is the FastAPI dependency that hands a session to a
route and guarantees it's closed afterwards.
"""

from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from config import DATABASE_URL

# SQLite needs check_same_thread=False because FastAPI runs sync route
# handlers in a threadpool — each request may land on a different thread.
_connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}

engine = create_engine(
    DATABASE_URL,
    connect_args=_connect_args,
    # pool_pre_ping avoids handing out dead connections after a DB restart
    pool_pre_ping=True,
)

SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False)


class Base(DeclarativeBase):
    """Declarative base class — every ORM model inherits from this."""


def get_db() -> Generator[Session, None, None]:
    """
    FastAPI dependency that yields a database session.

    The `finally` block guarantees the session is released even if the route
    raises, so a failed request never leaks a connection.
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    """
    Creates any missing tables. Called once at app startup.

    `create_all` only creates tables that don't exist yet — it never drops or
    alters existing ones, so existing user data is safe across restarts. For
    real schema migrations you'd add Alembic at this point.
    """
    # Import models here so their table definitions are registered on
    # Base.metadata before create_all() runs.
    from backend import models  # noqa: F401

    Base.metadata.create_all(bind=engine)
