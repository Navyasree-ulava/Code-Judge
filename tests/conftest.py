"""Helpers shared by every test file."""

import os
import subprocess
import sys
import uuid
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from api import queue
from api.database import engine as main_engine
from api.models import User
from api.seed import PROBLEMS, seed_problem
from judge import sandbox

ROOT = Path(__file__).parent.parent


@pytest.fixture
def no_containers_left_behind(monkeypatch):
    """Fail the test if any container it created still exists afterwards."""
    # A unique label, so test files running at the same time do not clash.
    label = f"code-judge-test-{uuid.uuid4().hex[:8]}"
    monkeypatch.setattr(sandbox, "LABEL", label)
    yield
    leftovers = subprocess.run(
        ["docker", "ps", "-aq", "--filter", f"label={label}"],
        capture_output=True, text=True, check=True,
    )
    assert leftovers.stdout.split() == []


@pytest.fixture
def solution_file(tmp_path, no_containers_left_behind):
    def write(code):
        path = tmp_path / "solution.py"
        path.write_text(code)
        return path

    return write


@pytest.fixture(scope="module")
def sessions():
    """Create an empty database, build its tables with Alembic, drop it at the end."""
    name = f"test_{uuid.uuid4().hex}"
    url = main_engine.url.set(database=name)
    admin = create_engine(main_engine.url, isolation_level="AUTOCOMMIT")
    with admin.connect() as connection:
        connection.execute(text(f"CREATE DATABASE {name}"))
    engine = create_engine(url)
    try:
        subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", "head"],
            cwd=ROOT, check=True,
            env={**os.environ, "DATABASE_URL": url.render_as_string(hide_password=False)},
        )
        make_session = sessionmaker(engine)
        with make_session() as session:
            seed_problem(session, PROBLEMS / "sum")
            session.add(User(email="owner@example.com", password_hash="unusable"))
            session.commit()
        yield make_session
    finally:
        engine.dispose()
        with admin.connect() as connection:
            connection.execute(text(f"DROP DATABASE {name}"))
        admin.dispose()


@pytest.fixture
def redis(monkeypatch):
    """A real Redis client using a temporary stream."""
    monkeypatch.setattr(queue, "STREAM", f"test-{uuid.uuid4().hex}")
    client = queue.connect(timeout=10)
    queue.create_group(client)
    yield client
    client.delete(queue.STREAM)
    client.close()
