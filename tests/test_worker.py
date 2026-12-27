"""Worker tests with a real database and queue. Needs: docker compose up -d"""

import os
import subprocess
import sys
import threading
import time
from collections import Counter
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from api import queue
from api.models import Problem, Submission, User
from judge import sandbox
from judge.verdict import Judgement, TestResult, Verdict
from languages import LANGUAGES
from worker import main as worker

ACCEPTED = Judgement(Verdict.ACCEPTED, None, 5)
BROKEN = Judgement(Verdict.SYSTEM_ERROR, 1, 0, "Docker is down")
LONG_AGO = datetime.now(timezone.utc) - timedelta(hours=1)


@pytest.fixture(autouse=True)
def use_test_database(sessions, redis, monkeypatch):
    monkeypatch.setattr(worker, "SessionLocal", sessions)
    monkeypatch.setattr(worker, "WAIT_FOR_WORK_MS", 100)
    yield
    with sessions() as session:
        session.query(Submission).delete()
        session.commit()


def add_submission(sessions, code="print(5)", **fields):
    with sessions() as session:
        problem = session.scalar(select(Problem))
        owner = session.scalar(select(User))
        submission = Submission(
            user_id=owner.id, problem=problem, language="python", source_code=code, **fields
        )
        session.add(submission)
        session.commit()
        return submission.id


def load(sessions, submission_id):
    with sessions() as session:
        return session.get(Submission, submission_id)


def waiting(redis):
    return redis.xlen(queue.STREAM)


def test_real_submission_gets_its_verdict(sessions, redis, no_containers_left_behind):
    submission_id = add_submission(sessions, "a, b = map(int, input().split())\nprint(a + b)")
    queue.enqueue(redis, submission_id)
    assert worker.work_once(redis, "a")
    saved = load(sessions, submission_id)
    assert (saved.status, saved.verdict, saved.attempts) == ("done", "Accepted", 1)
    assert (saved.passed_tests, saved.total_tests, saved.sample_results) == (3, 3, None)
    assert saved.finished_at is not None
    assert waiting(redis) == 0
    assert not worker.work_once(redis, "a")


def test_problem_limits_reach_the_judge(sessions, redis, monkeypatch):
    seen = []

    def spy(solution, tests, time_limit, memory_mb, language, run_all):
        seen.append((len(tests), time_limit, memory_mb, language.name))
        return ACCEPTED

    monkeypatch.setattr(worker, "judge", spy)
    queue.enqueue(redis, add_submission(sessions))
    worker.work_once(redis, "a")
    assert seen == [(3, 2.0, 256, "Python 3")]


def test_trying_the_examples_shows_what_was_printed(sessions, redis, no_containers_left_behind):
    code = "import sys; print(4); print('my note', file=sys.stderr)"
    submission_id = add_submission(sessions, code, samples_only=True)
    queue.enqueue(redis, submission_id)
    worker.work_once(redis, "a")
    saved = load(sessions, submission_id)
    assert (saved.passed_tests, saved.total_tests) == (0, 1)  # sum has 1 example, 3 tests
    [result] = saved.sample_results
    assert (result["verdict"], result["output"], result["error"]) == (
        "Wrong Answer", "4\n", "my note\n"
    )


def test_the_score_never_comes_with_hidden_output(sessions, redis, monkeypatch):
    passed = TestResult(Verdict.ACCEPTED, "hidden", "hidden", 5)
    failed = TestResult(Verdict.WRONG_ANSWER, "hidden", "hidden", 5)
    judged = Judgement(Verdict.WRONG_ANSWER, 3, 5, results=[passed, passed, failed])
    monkeypatch.setattr(worker, "judge", lambda *_: judged)
    submission_id = add_submission(sessions)
    queue.enqueue(redis, submission_id)
    worker.work_once(redis, "a")
    saved = load(sessions, submission_id)
    assert (saved.passed_tests, saved.total_tests, saved.sample_results) == (2, 3, None)


def test_only_compiler_messages_are_saved(sessions, redis, monkeypatch):
    """A program can print hidden test inputs to stderr, so that must not be shown."""
    for verdict, saved in [(Verdict.COMPILATION_ERROR, "text"), (Verdict.RUNTIME_ERROR, None)]:
        monkeypatch.setattr(worker, "judge", lambda *_: Judgement(verdict, detail="text"))
        submission_id = add_submission(sessions)
        queue.enqueue(redis, submission_id)
        worker.work_once(redis, "a")
        assert load(sessions, submission_id).compile_error == saved


def test_two_workers_share_the_load(sessions, redis, monkeypatch):
    done_by = []

    def slow_judge(*args):
        done_by.append(threading.current_thread().name)
        time.sleep(0.1)
        return ACCEPTED

    monkeypatch.setattr(worker, "judge", slow_judge)
    ids = [add_submission(sessions) for _ in range(10)]
    for submission_id in ids:
        queue.enqueue(redis, submission_id)

    def run(name):
        while worker.work_once(redis, name):
            pass

    threads = [threading.Thread(target=run, args=(n,), name=n) for n in ("a", "b")]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert all(load(sessions, i).attempts == 1 for i in ids)  # each judged exactly once
    assert set(Counter(done_by)) == {"a", "b"} and len(done_by) == 10


def test_killed_worker_is_replaced(sessions, redis, monkeypatch, no_containers_left_behind):
    """Kill a real worker process in the middle of a job."""
    # Like the API does. Without it, a slow start makes the sweeper queue it again.
    queued = datetime.now(timezone.utc)
    code = "import time; time.sleep(1.5); print(5)"
    submission_id = add_submission(sessions, code, enqueued_at=queued)
    queue.enqueue(redis, submission_id)
    url = sessions.kw["bind"].url.render_as_string(hide_password=False)
    victim = subprocess.Popen(
        [sys.executable, "-c",
         f"from judge import sandbox; sandbox.LABEL = '{sandbox.LABEL}'\n"
         "from worker.main import main; main()"],
        env={**os.environ, "DATABASE_URL": url, "QUEUE_STREAM": queue.STREAM},
        stderr=subprocess.DEVNULL,
    )
    try:
        deadline = time.monotonic() + 60  # it warms up every language first
        while load(sessions, submission_id).status != "running":
            assert time.monotonic() < deadline, "the worker never started the job"
            time.sleep(0.05)
    finally:
        victim.kill()  # no chance to clean up, like a power cut
        victim.wait()
    assert load(sessions, submission_id).status == "running"
    assert waiting(redis) == 1  # not acknowledged, so not lost

    monkeypatch.setattr(worker, "ABANDONED_AFTER_MS", 1000)
    time.sleep(1.1)
    assert worker.work_once(redis, "rescuer")
    saved = load(sessions, submission_id)
    assert (saved.status, saved.attempts) == ("done", 2)
    assert saved.verdict == "Wrong Answer"  # right for test 1 only
    assert waiting(redis) == 0

    # The dead worker's container may still exist. The cleanup removes it.
    monkeypatch.setattr(sandbox, "STALE_CONTAINER_SECONDS", -1)
    sandbox.remove_stale_containers()


def test_busy_worker_is_not_replaced(sessions, redis, monkeypatch):
    """A slow but living worker keeps its job, thanks to the heartbeat."""
    monkeypatch.setattr(worker, "ABANDONED_AFTER_MS", 600)
    started = threading.Event()

    def slow_judge(*args):
        started.set()
        time.sleep(2)
        return ACCEPTED

    monkeypatch.setattr(worker, "judge", slow_judge)
    submission_id = add_submission(sessions)
    queue.enqueue(redis, submission_id)
    busy = threading.Thread(target=worker.work_once, args=(redis, "busy"))
    busy.start()
    started.wait(5)
    time.sleep(1.2)  # twice the limit
    assert not worker.work_once(redis, "thief")
    busy.join()
    assert load(sessions, submission_id).attempts == 1


def test_only_the_first_verdict_is_stored(sessions):
    submission_id = add_submission(sessions, status="running")
    assert worker.save_verdict(submission_id, ACCEPTED)
    assert not worker.save_verdict(submission_id, Judgement(Verdict.WRONG_ANSWER, 1, 9))
    assert load(sessions, submission_id).verdict == "Accepted"


def test_repeated_message_is_not_judged_again(sessions, redis, monkeypatch):
    calls = []
    monkeypatch.setattr(worker, "judge", lambda *args: calls.append(1) or ACCEPTED)
    submission_id = add_submission(sessions)
    queue.enqueue(redis, submission_id)
    queue.enqueue(redis, submission_id)
    assert worker.work_once(redis, "a") and worker.work_once(redis, "a")
    assert len(calls) == 1
    assert waiting(redis) == 0


def test_our_own_failure_is_retried(sessions, redis, monkeypatch):
    results = iter([BROKEN, ACCEPTED])
    monkeypatch.setattr(worker, "judge", lambda *args: next(results))
    monkeypatch.setattr(worker, "ABANDONED_AFTER_MS", 50)
    submission_id = add_submission(sessions)
    queue.enqueue(redis, submission_id)
    worker.work_once(redis, "a")
    assert load(sessions, submission_id).verdict is None
    time.sleep(0.1)
    worker.work_once(redis, "a")
    assert load(sessions, submission_id).verdict == "Accepted"


def test_retries_do_not_go_on_forever(sessions, redis, monkeypatch):
    monkeypatch.setattr(worker, "judge", lambda *args: pytest.fail("must not be judged"))
    submission_id = add_submission(sessions, status="running", attempts=worker.MAX_ATTEMPTS)
    queue.enqueue(redis, submission_id)
    worker.work_once(redis, "a")
    assert load(sessions, submission_id).verdict == "System Error"
    assert waiting(redis) == 0


@pytest.mark.parametrize(
    "fields, queued",
    [
        ({"created_at": LONG_AGO}, 1),  # saved while Redis was down
        ({"created_at": LONG_AGO, "enqueued_at": LONG_AGO}, 1),  # Redis lost it
        ({}, 0),  # brand new: the API is about to queue it
        ({"created_at": LONG_AGO, "status": "done"}, 0),
    ],
    ids=["never-queued", "lost", "new", "done"],
)
def test_forgotten_submissions_are_queued(sessions, redis, fields, queued):
    add_submission(sessions, **fields)
    worker.queue_forgotten(redis)
    worker.queue_forgotten(redis)  # a second pass must not queue it twice
    assert waiting(redis) == queued


def test_only_old_containers_are_cleaned_up(no_containers_left_behind, monkeypatch):
    name = f"{sandbox.LABEL}-old"
    subprocess.run(
        ["docker", "create", "--name", name, "--label", f"{sandbox.LABEL}={int(time.time())}",
         LANGUAGES["python"].run.image], check=True, capture_output=True,
    )
    exists = lambda: subprocess.run(  # noqa: E731
        ["docker", "inspect", name], capture_output=True).returncode == 0
    sandbox.remove_stale_containers()
    assert exists()
    monkeypatch.setattr(sandbox, "STALE_CONTAINER_SECONDS", -1)
    sandbox.remove_stale_containers()
    assert not exists()
