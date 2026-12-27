"""Measures how fast submissions are judged with 1, 2 and 4 workers.

Run it with: python -m tests.measure_load

Eight simulated users each submit a correct solution, wait for the verdict and
submit again. Three in four submissions are Python, going through all problems,
and one in four is C++. The time to verdict is what PostgreSQL recorded, from
saving the submission to saving its verdict, so it includes waiting in the queue.
Each number of workers is measured twice, in the order 1 2 4 4 2 1, so a machine
that slowly gets faster or slower does not favour one of them.
"""

import argparse
import itertools
import os
import secrets
import statistics
import subprocess
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from api import security
from api.models import Submission, User
from api.seed import PROBLEMS
from tests.e2e_server import PYTHON, empty_system

API = "http://127.0.0.1:8002"
USERS_AT_ONCE = 8
ACCOUNTS = 200  # users take turns with these, to stay under the limit per account
SETTLE_SECONDS = 10  # not measured, while the queue fills up
ROUNDS = (1, 2, 4, 4, 2, 1)
CPP_SUM = """#include <bits/stdc++.h>
int main() { long long a, b; std::cin >> a >> b; std::cout << a + b; }
"""


def endless_jobs():
    python = [
        {"problem_slug": folder.name, "language": "python",
         "source_code": (folder / "solution.py").read_text(encoding="utf-8")}
        for folder in sorted(PROBLEMS.iterdir())
    ]
    cpp = {"problem_slug": "sum", "language": "cpp", "source_code": CPP_SUM}
    for index, job in enumerate(itertools.cycle(python)):
        yield job
        if index % 3 == 2:
            yield cpp


def start_workers(count: int, env: dict, folder: Path) -> list[subprocess.Popen]:
    """Start them and wait until every one has finished warming up."""
    logs = [folder / f"worker-{number}.log" for number in range(count)]
    workers = []
    for log in logs:
        with open(log, "w") as file:
            workers.append(subprocess.Popen([*PYTHON, "worker.main"], env=env, stderr=file))
    deadline = time.monotonic() + 120
    while not all(" started" in log.read_text() for log in logs):
        if time.monotonic() > deadline:
            stop_workers(workers)
            raise RuntimeError("workers did not start: " + "\n".join(map(Path.read_text, logs)))
        time.sleep(0.2)
    return workers


def stop_workers(workers: list[subprocess.Popen]) -> None:
    for worker in workers:
        worker.terminate()
    for worker in workers:
        worker.wait()


def measure(count: int, seconds: int, env: dict, tokens, jobs, sessions) -> list[Submission]:
    """Returns the submissions that were finished in the measured period."""
    workers = start_workers(count, env, Path(tempfile.mkdtemp()))
    stop = threading.Event()
    lock = threading.Lock()  # generators cannot be shared between threads without it

    def user():
        with httpx.Client(base_url=API, timeout=30) as client:
            while not stop.is_set():
                with lock:
                    job, token = next(jobs), next(tokens)
                headers = {"Authorization": f"Bearer {token}"}
                created = client.post("/submissions", json=job, headers=headers)
                created.raise_for_status()
                url = f"/submissions/{created.json()['id']}"
                while client.get(url, headers=headers).json()["status"] != "done":
                    time.sleep(0.2)

    try:
        with ThreadPoolExecutor(USERS_AT_ONCE) as pool:
            users = [pool.submit(user) for _ in range(USERS_AT_ONCE)]
            time.sleep(SETTLE_SECONDS)
            start = datetime.now(timezone.utc)
            time.sleep(seconds)
            stop.set()
        for finished in users:
            finished.result()  # raises the user's error, if there was one
    finally:
        stop_workers(workers)

    with sessions() as session:
        judged = session.scalars(
            select(Submission).where(
                Submission.finished_at >= start,
                Submission.finished_at < start + timedelta(seconds=seconds),
            )
        ).all()
        wrong = [(s.problem_slug, s.verdict) for s in judged if s.verdict != "Accepted"]
    assert not wrong, f"correct solutions were rejected: {wrong}"
    return judged


def main() -> None:
    parser = argparse.ArgumentParser(description="Measure judging speed.")
    parser.add_argument("--seconds", type=int, default=90, help="measured time per round")
    seconds = parser.parse_args().seconds

    env = empty_system("code_judge_load", "load-submissions")
    env["JWT_SECRET"] = security.SECRET = secrets.token_hex(32)
    sessions = sessionmaker(create_engine(env["DATABASE_URL"]), expire_on_commit=False)
    with sessions() as session:
        users = [User(email=f"{n}@example.com", password_hash="unusable") for n in range(ACCOUNTS)]
        session.add_all(users)
        session.commit()
        tokens = itertools.cycle([security.create_token(user.id) for user in users])

    results = {count: [] for count in ROUNDS}
    api = subprocess.Popen(
        [*PYTHON, "uvicorn", "api.main:app", "--port", "8002", "--log-level", "warning"], env=env
    )
    try:
        with httpx.Client(transport=httpx.HTTPTransport(retries=8)) as client:
            client.get(f"{API}/languages").raise_for_status()  # wait until it is up
        for count in ROUNDS:
            judged = measure(count, seconds, env, tokens, endless_jobs(), sessions)
            print(f"{count} workers: {len(judged)} judged in {seconds} s", flush=True)
            results[count] += judged
    finally:
        api.terminate()
        api.wait()

    lines = [
        "| Workers | Submissions per minute | p50 time to verdict | p95 time to verdict | Judged |",
        "| ---: | ---: | ---: | ---: | ---: |",
    ]
    for count, judged in results.items():
        times = [(s.finished_at - s.created_at).total_seconds() for s in judged]
        per_minute = len(judged) / (2 * seconds) * 60
        cuts = statistics.quantiles(times, n=100)
        lines.append(
            f"| {count} | {per_minute:.0f} | {cuts[49]:.1f} s | {cuts[94]:.1f} s | {len(judged)} |"
        )
    table = "\n".join(lines)
    print(table)
    if "GITHUB_STEP_SUMMARY" in os.environ:  # show it on the run's page on GitHub
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as summary:
            summary.write(table + "\n")
        print("::notice title=Load test::" + table.replace("\n", "%0A"))


if __name__ == "__main__":
    main()
