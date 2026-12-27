"""Runs the API and a worker on an empty database, for the browser tests."""

import os
import subprocess
import sys

from sqlalchemy import create_engine, text

from api.database import engine
from api.queue import connect

PYTHON = [sys.executable, "-m"]


def empty_system(database: str, stream: str) -> dict[str, str]:
    """Create a fresh database and queue. Returns the environment that uses them."""
    admin = create_engine(engine.url, isolation_level="AUTOCOMMIT")
    with admin.connect() as connection:
        connection.execute(text(f"DROP DATABASE IF EXISTS {database} WITH (FORCE)"))
        connection.execute(text(f"CREATE DATABASE {database}"))
    connect(timeout=5).delete(stream, "auth-attempts:127.0.0.1")

    url = engine.url.set(database=database).render_as_string(hide_password=False)
    env = {**os.environ, "DATABASE_URL": url, "QUEUE_STREAM": stream}
    subprocess.run([*PYTHON, "alembic", "upgrade", "head"], env=env, check=True)
    subprocess.run([*PYTHON, "api.seed"], env=env, check=True)
    return env


def main() -> None:
    env = empty_system("code_judge_e2e", "e2e-submissions")
    worker = subprocess.Popen([*PYTHON, "worker.main"], env=env)
    try:
        subprocess.run([*PYTHON, "uvicorn", "api.main:app", "--port", "8001"], env=env)
    finally:
        worker.terminate()
        worker.wait()


if __name__ == "__main__":
    main()
