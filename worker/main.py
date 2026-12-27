"""Takes submissions from the queue and judges them: python -m worker.main

Start more workers to judge more submissions at the same time.
"""

import logging
import os
import signal
import socket
import tempfile
import threading
import time
from dataclasses import asdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

from redis import Redis
from sqlalchemy import and_, or_, select, update

from api import queue
from api.database import SessionLocal
from api.models import Submission
from judge.sandbox import remove_stale_containers
from judge.verdict import Judgement, TestCase, Verdict, judge, warm_up
from languages import LANGUAGES

WAIT_FOR_WORK_MS = 2_000
ABANDONED_AFTER_MS = 30_000  # a silent worker is presumed dead after this
MAX_ATTEMPTS = 3
CLEANUP_EVERY_SECONDS = 10
UNQUEUED_AFTER = timedelta(seconds=10)  # gives the API time to queue it itself
LOST_AFTER = timedelta(minutes=5)

logger = logging.getLogger("worker")


def judge_submission(submission_id: int) -> bool:
    """Judge one submission. Returns False if it should be tried again."""
    with SessionLocal() as session:
        # Locking the row stops two workers from both counting the same attempt.
        submission = session.get(Submission, submission_id, with_for_update=True)
        if submission is None or submission.status == "done":
            return True  # a repeated message: nothing left to do
        if submission.attempts >= MAX_ATTEMPTS:
            session.rollback()
            save_verdict(submission_id, Judgement(Verdict.SYSTEM_ERROR))
            return True
        submission.attempts += 1
        submission.status = "running"
        attempts = submission.attempts
        source_code = submission.source_code
        language = LANGUAGES[submission.language]
        problem = submission.problem
        time_limit, memory_mb = problem.time_limit_ms / 1000, problem.memory_limit_mb
        samples_only = submission.samples_only
        tests = [
            TestCase(test.input, test.expected_output)
            for test in problem.test_cases
            if test.is_sample or not samples_only
        ]
        submission.total_tests = len(tests)
        session.commit()

    with tempfile.TemporaryDirectory() as folder:
        solution = Path(folder) / "solution"
        solution.write_bytes(source_code.encode())
        # Someone trying the examples wants to see all of them, even after a mistake.
        result = judge(solution, tests, time_limit, memory_mb, language, samples_only)

    if result.verdict == Verdict.SYSTEM_ERROR:
        logger.error("submission %s attempt %s: %s", submission_id, attempts, result.detail)
        if attempts < MAX_ATTEMPTS:
            return False
    save_verdict(submission_id, result, show_output=samples_only)
    return True


def save_verdict(submission_id: int, result: Judgement, show_output: bool = False) -> bool:
    """Store the verdict unless there already is one: the first to finish wins.

    Set `show_output` only when every test was an example. Otherwise a program
    could print hidden test inputs, and its author would read them there.
    """
    with SessionLocal() as session:
        saved = session.execute(
            update(Submission)
            .where(Submission.id == submission_id, Submission.status != "done")
            .values(
                status="done",
                verdict=result.verdict.value,
                failed_test=result.failed_test,
                runtime_ms=result.runtime_ms,
                # Our own failure says nothing about the code, so it gets no score.
                passed_tests=(
                    None if result.verdict == Verdict.SYSTEM_ERROR else result.passed
                ),
                sample_results=(
                    [asdict(test) for test in result.results] if show_output else None
                ),
                compile_error=(
                    result.detail if result.verdict == Verdict.COMPILATION_ERROR else None
                ),
                finished_at=datetime.now(timezone.utc),
            )
        )
        session.commit()
        return saved.rowcount == 1


def queue_forgotten(redis: Redis) -> None:
    """Queue submissions that never reached the queue, or that it lost."""
    now = datetime.now(timezone.utc)
    never_queued = and_(
        Submission.enqueued_at.is_(None), Submission.created_at < now - UNQUEUED_AFTER
    )
    lost = Submission.enqueued_at < now - LOST_AFTER
    with SessionLocal() as session:
        forgotten = session.scalars(
            select(Submission)
            .where(Submission.status != "done", or_(never_queued, lost))
            .order_by(Submission.id)
            .limit(100)
            .with_for_update(skip_locked=True)  # two workers never pick the same rows
        ).all()
        for submission in forgotten:
            queue.enqueue(redis, submission.id)
            submission.enqueued_at = now
        session.commit()


class Heartbeat:
    """While a job runs, keeps telling Redis that this worker is alive."""

    def __init__(self, redis: Redis, worker: str, message_id: str):
        self.args = (redis, worker, message_id)
        self.finished = threading.Event()
        self.thread = threading.Thread(target=self.beat, daemon=True)

    def beat(self) -> None:
        while not self.finished.wait(ABANDONED_AFTER_MS / 1000 / 3):
            try:
                queue.still_working(*self.args)
            except Exception:
                logger.warning("heartbeat failed", exc_info=True)

    def __enter__(self):
        self.thread.start()

    def __exit__(self, *error):
        self.finished.set()
        self.thread.join()


def work_once(redis: Redis, worker: str) -> bool:
    """Handle at most one message. Returns whether there was one."""
    message = queue.take_abandoned(redis, worker, ABANDONED_AFTER_MS) or queue.take_new(
        redis, worker, WAIT_FOR_WORK_MS
    )
    if message is None:
        return False
    message_id, submission_id = message
    logger.info("judging submission %s", submission_id)
    with Heartbeat(redis, worker, message_id):
        finished = judge_submission(submission_id)
    if finished:
        # Only now. If we die before this line, another worker takes over.
        queue.acknowledge(redis, message_id)
    return True


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    worker = f"{socket.gethostname()}-{os.getpid()}"
    redis = queue.connect(timeout=10)  # must be longer than WAIT_FOR_WORK_MS

    stopping = threading.Event()
    for name in (signal.SIGINT, signal.SIGTERM):  # Ctrl+C, or a normal stop request
        signal.signal(name, lambda *_: stopping.set())

    warm_up()
    logger.info("worker %s started", worker)
    next_cleanup = 0.0
    while not stopping.is_set():
        try:
            if time.monotonic() >= next_cleanup:
                next_cleanup = time.monotonic() + CLEANUP_EVERY_SECONDS
                queue.create_group(redis)
                queue_forgotten(redis)
                remove_stale_containers()
            work_once(redis, worker)
        except Exception:
            # For example Redis, PostgreSQL or Docker is down. Unfinished
            # messages were not acknowledged, so they are tried again.
            logger.exception("something failed, trying again soon")
            stopping.wait(2)
    logger.info("worker %s stopped", worker)


if __name__ == "__main__":
    main()
