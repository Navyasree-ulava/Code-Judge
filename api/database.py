"""Connection to PostgreSQL."""

import os

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

DATABASE_URL = os.environ.get(
    "DATABASE_URL", "postgresql+psycopg://judge:judge@127.0.0.1:5433/code_judge"
)

# pool_pre_ping replaces connections that died, e.g. after a database restart.
engine = create_engine(DATABASE_URL, pool_pre_ping=True)
SessionLocal = sessionmaker(engine)


class Base(DeclarativeBase):
    pass


def get_session():
    """Give each API request its own session and close it afterwards."""
    with SessionLocal() as session:
        yield session
