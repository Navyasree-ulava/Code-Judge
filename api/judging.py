"""Judge a saved submission. TEMPORARY: Milestone 3 moves this into a worker."""

import tempfile
import threading
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy.orm import Session

from api.models import Submission
from judge.verdict import TestCase, judge

# Too many programs at once would slow each other into unfair time limits.
judging_slots = threading.Semaphore(2)


def judge_submission(session: Session, submission: Submission) -> None:
    problem = submission.problem
    tests = [TestCase(test.input, test.expected_output) for test in problem.test_cases]
    source_code = submission.source_code
    time_limit, memory_mb = problem.time_limit_ms / 1000, problem.memory_limit_mb
    session.commit()  # hand back the database connection while we wait and judge

    with judging_slots, tempfile.TemporaryDirectory() as folder:
        submission.status = "running"
        session.commit()
        solution = Path(folder) / "solution.py"
        solution.write_bytes(source_code.encode())
        result = judge(solution, tests, time_limit, memory_mb)

    submission.status = "done"
    submission.verdict = result.verdict.value
    submission.failed_test = result.failed_test
    submission.runtime_ms = result.runtime_ms
    submission.finished_at = datetime.now(timezone.utc)
    session.commit()
