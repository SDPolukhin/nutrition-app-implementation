from collections.abc import Iterator
from functools import lru_cache
from uuid import UUID

from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import get_settings


class Base(DeclarativeBase):
    """Declarative base for all ORM models."""


@lru_cache(maxsize=1)
def get_engine() -> Engine:
    settings = get_settings()
    engine = create_engine(
        settings.database_url,
        pool_pre_ping=True,
        pool_size=10,
        max_overflow=20,
        future=True,
    )

    # Seed safe session-level defaults for the variables RLS policies read.
    # Without these, an unauthenticated request hits `current_setting(...,
    # true)` returning '' — and `''::UUID[]` raises "malformed array
    # literal", crashing every RLS-gated query before SET LOCAL has a
    # chance to run. SET LOCAL inside a transaction still overrides these
    # for the request's duration.
    #
    # The explicit commit is load-bearing: ``SET`` (without LOCAL) issued
    # inside psycopg's implicit transaction reverts on the next ROLLBACK
    # the connection sees. Without committing here, a single failed
    # request would un-seed the connection for every subsequent request
    # that the pool hands the same connection out to.
    @event.listens_for(engine, "connect")
    def _seed_rls_defaults(dbapi_conn, _record) -> None:
        cur = dbapi_conn.cursor()
        try:
            cur.execute("SET app.user_family_ids = '{}'")
            cur.execute(
                "SET app.current_user_id = '00000000-0000-0000-0000-000000000000'"
            )
            cur.execute(
                "SET app.current_family_id = '00000000-0000-0000-0000-000000000000'"
            )
        finally:
            cur.close()
        dbapi_conn.commit()

    return engine


@lru_cache(maxsize=1)
def _session_factory() -> sessionmaker[Session]:
    return sessionmaker(
        bind=get_engine(),
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )


def get_db() -> Iterator[Session]:
    session = _session_factory()()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def set_rls_session_vars(
    db: Session,
    *,
    user_id: UUID,
    family_id: UUID,
    user_family_ids: list[UUID],
) -> None:
    """Set the SET LOCAL variables used by RLS policies.

    Must be called inside an active transaction. SET LOCAL applies for the
    duration of the current transaction.
    """
    family_array = "{" + ",".join(str(fid) for fid in user_family_ids) + "}"
    db.execute(
        text("SELECT set_config('app.current_user_id', :uid, true)"),
        {"uid": str(user_id)},
    )
    db.execute(
        text("SELECT set_config('app.current_family_id', :fid, true)"),
        {"fid": str(family_id)},
    )
    db.execute(
        text("SELECT set_config('app.user_family_ids', :fids, true)"),
        {"fids": family_array},
    )


def set_rls_current_user(db: Session, user_id: UUID) -> None:
    """Bootstrap helper: set only ``app.current_user_id``.

    Used by /auth/login and the auth middleware to read the caller's own
    family_members rows (via the ``user_id = current_user_id`` policy
    branch) before the full family list is known and the rest of the RLS
    vars can be populated.
    """
    db.execute(
        text("SELECT set_config('app.current_user_id', :uid, true)"),
        {"uid": str(user_id)},
    )
