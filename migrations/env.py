"""Tells Alembic which database to change and what the tables should look like."""

from alembic import context

from api import models  # noqa: F401  (importing it registers the tables on Base)
from api.database import Base, engine

with engine.connect() as connection:
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()
