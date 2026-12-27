"""Runs the API and a worker on an empty database, for the browser tests."""

import os
import subprocess
import sys

from sqlalchemy import create_engine, text

from api.database import engine
from api.queue import connect

DATABASE = "code_judge_e2e"
STREAM = "e2e-submissions"


def main() -> None:
    admin = create_engine(engine.url, isolation_level="AUTOCOMMIT")
    with admin.connect() as connection:
        connection.execute(text(f"DROP DATABASE IF EXISTS {DATABASE} WITH (FORCE)"))
        connection.execute(text(f"CREATE DATABASE {DATABASE}"))
    connect(timeout=5).delete(STREAM, "auth-attempts:127.0.0.1")

    url = engine.url.set(database=DATABASE).render_as_string(hide_password=False)
    env = {**os.environ, "DATABASE_URL": url, "QUEUE_STREAM": STREAM}
    python = [sys.executable, "-m"]
    subprocess.run([*python, "alembic", "upgrade", "head"], env=env, check=True)
    subprocess.run([*python, "api.seed"], env=env, check=True)
    worker = subprocess.Popen([*python, "worker.main"], env=env)
    try:
        subprocess.run([*python, "uvicorn", "api.main:app", "--port", "8001"], env=env)
    finally:
        worker.terminate()
        worker.wait()


if __name__ == "__main__":
    main()
