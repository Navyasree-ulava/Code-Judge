"""API tests against a real, temporary database. Needs: docker compose up -d"""

import os
import subprocess
import sys
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.orm import sessionmaker

from api import judging
from api.database import engine as main_engine
from api.database import get_session
from api.main import app
from api.models import Problem, Submission, TestCase
from api.schemas import MAX_SOURCE_BYTES
from api.seed import PROBLEMS, seed_problem
from judge.verdict import Judgement, Verdict

ROOT = Path(__file__).parent.parent
CORRECT = "a, b = map(int, input().split())\nprint(a + b)"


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
            session.commit()
        yield make_session
    finally:
        engine.dispose()
        with admin.connect() as connection:
            connection.execute(text(f"DROP DATABASE {name}"))
        admin.dispose()


@pytest.fixture
def client(sessions, no_containers_left_behind):
    def test_session():
        with sessions() as session:
            yield session

    app.dependency_overrides[get_session] = test_session
    yield TestClient(app)
    app.dependency_overrides.clear()


@pytest.fixture
def fake_judge(monkeypatch):
    """Skip Docker in tests that are not about judging."""
    monkeypatch.setattr(judging, "judge", lambda *args: Judgement(Verdict.ACCEPTED, None, 5))


def submit(client, **changes):
    body = {"problem_slug": "sum", "language": "python", "source_code": CORRECT, **changes}
    return client.post("/submissions", json=body)


@pytest.mark.parametrize(
    "code, verdict, failed_test",
    [(CORRECT, "Accepted", None), ("print(5)", "Wrong Answer", 2)],
)
def test_submit_then_read_verdict(client, code, verdict, failed_test):
    created = submit(client, source_code=code)
    assert created.status_code == 201
    result = client.get(f"/submissions/{created.json()['id']}").json()
    assert (result["status"], result["verdict"], result["failed_test"]) == (
        "done", verdict, failed_test,
    )
    assert result["source_code"] == code
    assert result["runtime_ms"] > 0
    assert result["finished_at"] is not None


def test_problem_limits_reach_the_judge(client, monkeypatch):
    seen = []

    def spy(solution, tests, time_limit, memory_mb):
        seen.append((len(tests), time_limit, memory_mb))
        return Judgement(Verdict.ACCEPTED)

    monkeypatch.setattr(judging, "judge", spy)
    submit(client)
    assert seen == [(3, 2.0, 256)]


def test_problem_list(client):
    assert client.get("/problems").json() == [
        {"slug": "sum", "title": "Sum", "difficulty": "easy"}
    ]


def test_hidden_tests_are_never_returned(client, fake_judge):
    problem = client.get("/problems/sum")
    assert problem.json()["samples"] == [{"input": "2 3\n", "expected_output": "5\n"}]

    submission_id = submit(client).json()["id"]
    responses = [client.get("/problems"), problem, client.get(f"/submissions/{submission_id}")]
    for response in responses:
        assert response.status_code == 200
        assert "1000000000000" not in response.text  # input of hidden test 3
        assert "-10 4" not in response.text  # input of hidden test 2


def test_unknown_ids_give_404(client):
    assert client.get("/problems/nope").status_code == 404
    assert client.get("/submissions/999999").status_code == 404
    assert submit(client, problem_slug="nope").status_code == 404


@pytest.mark.parametrize(
    "changes",
    [
        {"source_code": "x" * (MAX_SOURCE_BYTES + 1)},
        {"source_code": "é" * (MAX_SOURCE_BYTES // 2 + 1)},  # 2 bytes per character
        {"source_code": "a\0b"},
        {"language": "cobol"},
    ],
    ids=["too-big", "too-big-in-bytes", "nul", "language"],
)
def test_bad_submissions_are_rejected(client, changes):
    assert submit(client, **changes).status_code == 422


def test_largest_allowed_source_is_accepted(client, fake_judge):
    assert submit(client, source_code="x" * MAX_SOURCE_BYTES).status_code == 201


def test_submission_is_saved_before_judging(client, sessions, monkeypatch):
    def crash(*args):
        raise RuntimeError("judge crashed")

    monkeypatch.setattr(judging, "judge", crash)
    code = "print('saved before the crash')"
    with pytest.raises(RuntimeError):
        submit(client, source_code=code)
    with sessions() as session:
        saved = session.scalar(select(Submission).where(Submission.source_code == code))
        assert saved.status == "running"


def test_seeding_twice_does_not_duplicate(sessions):
    with sessions() as session:
        seed_problem(session, PROBLEMS / "sum")
        session.commit()
        assert session.scalar(select(func.count()).select_from(Problem)) == 1
        assert session.scalar(select(func.count()).select_from(TestCase)) == 3
