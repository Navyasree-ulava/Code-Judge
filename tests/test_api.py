"""API tests with a real, temporary database and queue. Needs: docker compose up -d"""

import subprocess
import sys
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from api import main, queue, security
from api.database import get_session
from api.main import app, count_streak, get_queue
from api.models import Problem, Submission, TestCase, User
from api.schemas import MAX_SOURCE_BYTES
from api.security import create_token, password_matches
from api.seed import PROBLEMS, seed_problem

CORRECT = "a, b = map(int, input().split())\nprint(a + b)"


PASSWORD = "correct horse"


@pytest.fixture
def visitor(sessions, redis, monkeypatch):
    """A client that is not logged in."""
    monkeypatch.setattr(main, "AUTH_ATTEMPTS_PER_MINUTE", 10_000)

    def test_session():
        with sessions() as session:
            yield session

    app.dependency_overrides[get_session] = test_session
    app.dependency_overrides[get_queue] = lambda: redis
    yield TestClient(app)
    app.dependency_overrides.clear()


def log_in_new_user(visitor):
    """Register, log in and return a client that sends the token."""
    credentials = {"email": f"{uuid.uuid4().hex}@example.com", "password": PASSWORD}
    assert visitor.post("/auth/register", json=credentials).status_code == 201
    token = visitor.post("/auth/login", json=credentials).json()["access_token"]
    return TestClient(app, headers={"Authorization": f"Bearer {token}"})


@pytest.fixture
def client(visitor):
    return log_in_new_user(visitor)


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
        {"slug": "sum", "title": "Sum", "difficulty": "easy", "points": 10,
         "progress": None, "submissions": 0, "accepted_percent": None}
    ]


def finish(client, sessions, verdict, **changes):
    """Submit, and pretend that a worker judged it."""
    submission_id = submit(client).json()["id"]
    with sessions() as session:
        submission = session.get(Submission, submission_id)
        submission.status, submission.verdict = "done", verdict
        for name, value in changes.items():
            setattr(submission, name, value)
        session.commit()
    return submission_id


def test_acceptance_ignores_our_own_errors(client, sessions):
    def shown():
        problem = client.get("/problems").json()[0]
        return problem["submissions"], problem["accepted_percent"]

    with sessions() as session:
        session.query(Submission).delete()
        session.commit()
    submit(client)  # still queued, so it does not count yet
    finish(client, sessions, "System Error")
    assert shown() == (0, None)
    for verdict in ("Accepted", "Wrong Answer", "Accepted"):
        finish(client, sessions, verdict)
    assert shown() == (3, 67)


def test_profile_counts_only_my_work(visitor, sessions):
    alice, bob = log_in_new_user(visitor), log_in_new_user(visitor)
    now = datetime.now(timezone.utc)
    finish(alice, sessions, "Accepted")
    finish(alice, sessions, "Accepted")  # points are given once per problem
    finish(alice, sessions, "Wrong Answer", created_at=now - timedelta(days=1))
    finish(alice, sessions, "Wrong Answer", created_at=now - timedelta(days=3))

    profile = alice.get("/profile").json()
    assert (profile["points"], profile["submissions"], profile["accepted"]) == (10, 4, 2)
    assert profile["levels"][0] == {"level": "easy", "solved": 1, "total": 1}
    assert profile["streak"] == 2
    assert [day["submissions"] for day in profile["active_days"]] == [1, 1, 2]
    assert bob.get("/profile").json()["points"] == 0
    assert visitor.get("/profile").status_code == 401


def test_days_follow_the_users_clock(client, sessions):
    # 20:00 in London is already the next day in India, 5.5 hours ahead.
    created = datetime.now(timezone.utc).replace(hour=20, minute=0) - timedelta(days=5)
    finish(client, sessions, "Accepted", created_at=created)
    days = [
        client.get("/profile", params={"utc_offset": offset}).json()["active_days"][0]["day"]
        for offset in (0, 330)
    ]
    assert days == [str(created.date()), str(created.date() + timedelta(days=1))]


@pytest.mark.parametrize(
    "days_ago, streak", [([], 0), ([0], 1), ([1, 2], 2), ([0, 1, 3], 2), ([2, 3], 0)]
)
def test_streak(days_ago, streak):
    today = date(2026, 3, 1)
    assert count_streak({today - timedelta(days=n) for n in days_ago}, today) == streak


def test_languages_can_all_be_submitted(client):
    languages = client.get("/languages").json()
    assert [language["id"] for language in languages] == ["python", "cpp"]
    for language in languages:
        created = submit(client, language=language["id"], source_code=language["starter"])
        assert created.status_code == 201


def test_problem_list_shows_only_my_progress(visitor, sessions):
    alice, bob = log_in_new_user(visitor), log_in_new_user(visitor)

    def progress_after(verdict):
        finish(alice, sessions, verdict)
        return alice.get("/problems").json()[0]["progress"]

    assert progress_after("Wrong Answer") == "attempted"
    assert progress_after("Accepted") == "solved"
    assert progress_after("Wrong Answer") == "solved"  # a later mistake does not undo it
    assert bob.get("/problems").json()[0]["progress"] is None
    assert visitor.get("/problems").json()[0]["progress"] is None


def test_history_can_be_for_one_problem(client):
    submission_id = submit(client).json()["id"]
    mine = client.get("/submissions", params={"problem": "sum"}).json()
    assert [s["id"] for s in mine] == [submission_id]
    assert client.get("/submissions", params={"problem": "other"}).json() == []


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


def test_password_is_stored_only_as_an_argon2_hash(visitor, sessions):
    body = {"email": "hash@example.com", "password": PASSWORD}
    response = visitor.post("/auth/register", json=body)
    assert set(response.json()) == {"id", "email"}
    with sessions() as session:
        stored = session.scalar(select(User).where(User.email == body["email"])).password_hash
    assert stored.startswith("$argon2id$")
    assert PASSWORD not in stored
    assert password_matches(stored, PASSWORD) and not password_matches(stored, "wrong")


def test_email_is_unique_whatever_the_capitals(visitor):
    body = {"email": "Same@Example.com", "password": PASSWORD}
    assert visitor.post("/auth/register", json=body).status_code == 201
    body["email"] = "same@example.COM"
    assert visitor.post("/auth/register", json=body).status_code == 409
    assert visitor.post("/auth/login", json=body).status_code == 200


@pytest.mark.parametrize(
    "email, password",
    [("not-an-email", PASSWORD), ("a\0b@example.com", PASSWORD), ("a@example.com", "short")],
)
def test_bad_registration_is_rejected(visitor, email, password):
    response = visitor.post("/auth/register", json={"email": email, "password": password})
    assert response.status_code == 422


def test_failed_logins_look_the_same(visitor):
    visitor.post("/auth/register", json={"email": "real@example.com", "password": PASSWORD})
    wrong = visitor.post("/auth/login", json={"email": "real@example.com", "password": "x" * 8})
    unknown = visitor.post("/auth/login", json={"email": "no@example.com", "password": PASSWORD})
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()


def test_submissions_need_a_login(visitor):
    assert submit(visitor).status_code == 401
    assert visitor.get("/submissions").status_code == 401
    assert visitor.get("/submissions/1").status_code == 401
    assert visitor.get("/problems").status_code == 200  # reading problems is public


def test_forged_and_expired_tokens_are_rejected(visitor, sessions, monkeypatch):
    with sessions() as session:
        user_id = session.scalar(select(User.id))

    def status(token):
        return visitor.get(
            "/submissions", headers={"Authorization": f"Bearer {token}"}
        ).status_code

    good = create_token(user_id)
    unsigned = jwt.encode({"sub": str(user_id), "exp": 9999999999}, None, algorithm="none")
    forged = jwt.encode({"sub": str(user_id), "exp": 9999999999}, "x" * 32, algorithm="HS256")
    monkeypatch.setattr(security, "TOKEN_LIFETIME", timedelta(seconds=-1))
    expired = create_token(user_id)
    assert status(good) == 200
    assert [status(t) for t in (unsigned, forged, expired, "junk")] == [401] * 4


def test_users_cannot_read_each_others_submissions(visitor):
    alice, bob = log_in_new_user(visitor), log_in_new_user(visitor)
    submission_id = submit(alice).json()["id"]
    assert alice.get(f"/submissions/{submission_id}").status_code == 200
    other = bob.get(f"/submissions/{submission_id}")
    missing = bob.get("/submissions/999999")
    assert other.status_code == missing.status_code == 404
    assert other.json() == missing.json()
    assert [s["id"] for s in alice.get("/submissions").json()] == [submission_id]
    assert bob.get("/submissions").json() == []


def test_history_is_newest_first_and_in_pages(client, monkeypatch):
    monkeypatch.setattr(main, "HISTORY_PAGE_SIZE", 2)
    ids = [submit(client).json()["id"] for _ in range(3)]
    first = client.get("/submissions").json()
    assert [s["id"] for s in first] == [ids[2], ids[1]]
    assert (first[0]["problem_slug"], first[0]["problem_title"]) == ("sum", "Sum")
    second = client.get("/submissions", params={"before": ids[1]}).json()
    assert [s["id"] for s in second] == [ids[0]]


def test_submission_limit_is_per_user_even_when_sent_together(visitor, monkeypatch):
    monkeypatch.setattr(main, "SUBMISSIONS_PER_MINUTE", 3)
    busy, other = log_in_new_user(visitor), log_in_new_user(visitor)
    with ThreadPoolExecutor(8) as pool:
        codes = list(pool.map(lambda _: submit(busy).status_code, range(8)))
    assert sorted(codes) == [201] * 3 + [429] * 5
    assert submit(other).status_code == 201


def test_trying_the_examples_counts_for_nothing(client, sessions, monkeypatch):
    before = client.get("/problems").json()
    created = submit(client, samples_only=True).json()["id"]
    with sessions() as session:
        run = session.get(Submission, created)
        run.status, run.verdict = "done", "Accepted"
        run.sample_results = [
            {"verdict": "Accepted", "output": "5\n", "error": "", "runtime_ms": 9}
        ]
        session.commit()

    result = client.get(f"/submissions/{created}").json()
    assert result["samples_only"] and result["sample_results"][0]["output"] == "5\n"
    assert client.get("/problems").json() == before  # not solved, not attempted, not counted
    assert client.get("/submissions").json() == []
    profile = client.get("/profile").json()
    assert (profile["points"], profile["submissions"], profile["accepted"]) == (0, 0, 0)
    assert (profile["streak"], profile["active_days"]) == (0, [])

    # It has a limit of its own, and does not use up the one for submitting.
    monkeypatch.setattr(main, "SUBMISSIONS_PER_MINUTE", 1)
    monkeypatch.setattr(main, "SAMPLE_RUNS_PER_MINUTE", 2)
    codes = [submit(client, samples_only=True).status_code for _ in range(2)]
    assert codes == [201, 429]
    assert submit(client).status_code == 201


def test_password_guessing_is_limited(visitor, redis, monkeypatch):
    redis.delete("auth-attempts:testclient")
    monkeypatch.setattr(main, "AUTH_ATTEMPTS_PER_MINUTE", 3)
    guess = {"email": "victim@example.com", "password": "wrong guess"}
    codes = [visitor.post("/auth/login", json=guess).status_code for _ in range(5)]
    assert codes == [401, 401, 401, 429, 429]
    redis.delete("auth-attempts:testclient")
