"""Engine/session factory. Configuration comes from environment variables only."""
from __future__ import annotations

import os

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker


def make_engine(database_url: str | None = None):
    url = database_url or os.environ.get("DATABASE_URL")
    if not url:
        raise RuntimeError("DATABASE_URL environment variable is required")
    return create_engine(url, pool_pre_ping=True)


def make_session_factory(database_url: str | None = None):
    return sessionmaker(bind=make_engine(database_url), expire_on_commit=False)
