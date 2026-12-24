"""Conexão do worker com o Postgres do Supabase (connection string do pooler, role com acesso ao
schema "HubDedAI" e ao Vault)."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from hub.config import settings


class Base(DeclarativeBase):
    pass


@lru_cache
def engine() -> Engine:
    # prepare_threshold=None: compatível com o pooler do Supabase em modo transação.
    return create_engine(settings().database_url, pool_pre_ping=True, connect_args={"prepare_threshold": None})


@lru_cache
def _factory() -> sessionmaker[Session]:
    return sessionmaker(bind=engine(), expire_on_commit=False)


@contextmanager
def session_scope() -> Iterator[Session]:
    session = _factory()()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
