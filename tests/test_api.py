"""API tests with a real, temporary database and queue. Needs: docker compose up -d"""

import subprocess
import sys

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from api import queue
from api.database import get_session
from api.main import app, get_queue
from api.models import Problem, Submission, TestCase
from api.schemas import MAX_SOURCE_BYTES
from api.seed import PROBLEMS, seed_problem

CORRECT = "a, b = map(int, input().split())\nprint(a + b)"


@pytest.fixture
def client(sessions, redis):
    def test_session():
        with sessions() as session:
            yield session

    app.dependency_overrides[get_session] = test_session
    app.dependency_overrides[get_queue] = lambda: redis
    yield TestClient(app)
    app.dependency_overrides.clear()


def submit(client, **changes):
    body = {"problem_slug": "sum", "language": "python", "source_code": CORRECT, **changes}
    return client.post("/submissions", json=body)


def test_submission_is_queued_and_returned_at_once(client, redis):
    created = submit(client)
    assert created.status_code == 201
    submission_id = created.json()["id"]

    result = client.get(f"/submissions/{submission_id}").json()
    assert (result["status"], result["verdict"]) == ("queued", None)
    assert result["source_code"] == CORRECT
    assert queue.take_new(redis, "test", 1000)[1] == submission_id


def test_submission_is_accepted_while_redis_is_down(client, sessions, monkeypatch):
    monkeypatch.setattr(queue, "REDIS_URL", "redis://127.0.0.1:1/0")  # nothing listens here
    broken = queue.connect(timeout=1)
    monkeypatch.setitem(app.dependency_overrides, get_queue, lambda: broken)
    created = submit(client)
    assert created.status_code == 201
    with sessions() as session:
        saved = session.get(Submission, created.json()["id"])
        assert (saved.status, saved.enqueued_at) == ("queued", None)


def test_api_does_not_load_the_sandbox():
    code = "import sys, api.main; print([m for m in sys.modules if m.startswith('judge')])"
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert result.stdout == "[]\n", result.stderr


def test_problem_list(client):
    assert client.get("/problems").json() == [
        {"slug": "sum", "title": "Sum", "difficulty": "easy"}
    ]


def test_hidden_tests_are_never_returned(client):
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


def test_largest_allowed_source_is_accepted(client):
    assert submit(client, source_code="x" * MAX_SOURCE_BYTES).status_code == 201


def test_seeding_twice_does_not_duplicate(sessions):
    with sessions() as session:
        seed_problem(session, PROBLEMS / "sum")
        session.commit()
        assert session.scalar(select(func.count()).select_from(Problem)) == 1
        assert session.scalar(select(func.count()).select_from(TestCase)) == 3
