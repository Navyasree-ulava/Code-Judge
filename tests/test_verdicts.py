"""Ordinary solutions to problems/sum get the right verdicts."""

import subprocess
import sys
from pathlib import Path

import pytest

from judge import sandbox
from judge.sandbox import RunResult
from judge.verdict import Verdict, decide, judge, load_tests

ROOT = Path(__file__).parent.parent
SUM = ROOT / "problems" / "sum"
CORRECT = "a, b = map(int, input().split())\nprint(a + b)\n"


@pytest.mark.parametrize(
    "code, verdict, failed_test",
    [
        (CORRECT, Verdict.ACCEPTED, None),
        ("print(5)", Verdict.WRONG_ANSWER, 2),  # right for test 1 only
        ("1 / 0", Verdict.RUNTIME_ERROR, 1),
        (CORRECT + "1 / 0", Verdict.RUNTIME_ERROR, 1),  # right answer, then crash
        ("while True: pass", Verdict.TIME_LIMIT, 1),
    ],
    ids=["correct", "wrong", "crash", "answer-then-crash", "infinite-loop"],
)
def test_verdict(solution_file, code, verdict, failed_test):
    result = judge(solution_file(code), load_tests(SUM))
    assert (result.verdict, result.failed_test) == (verdict, failed_test), result.detail


def test_docker_failure_is_system_error(solution_file, monkeypatch):
    monkeypatch.setattr(sandbox, "IMAGE", "code-judge-no-such-image")
    result = judge(solution_file(CORRECT), load_tests(SUM))
    assert result.verdict == Verdict.SYSTEM_ERROR


@pytest.mark.parametrize(
    "changes, verdict",
    [
        ({"output_exceeded": True, "exit_code": 137}, Verdict.OUTPUT_LIMIT),
        ({"oom_killed": True, "exit_code": 137}, Verdict.MEMORY_LIMIT),
        ({"timed_out": True, "exit_code": 137}, Verdict.TIME_LIMIT),
        ({"timed_out": True}, Verdict.TIME_LIMIT),  # finished, but too late
        ({"exit_code": 137}, Verdict.RUNTIME_ERROR),  # the program killed itself
    ],
)
def test_limits_are_checked_before_exit_code_and_output(changes, verdict):
    normal = dict(stdout="5\n", stderr="", exit_code=0, runtime_ms=1,
                  timed_out=False, oom_killed=False, output_exceeded=False)
    assert decide(RunResult(**{**normal, **changes}), "5\n") == verdict


def test_tests_load_in_number_order(tmp_path):
    (tmp_path / "tests").mkdir()
    for number in (1, 2, 10):
        for suffix in ("in", "out"):
            (tmp_path / "tests" / f"{number}.{suffix}").write_text(str(number))
    assert [test.input for test in load_tests(tmp_path)] == ["1", "2", "10"]


def test_command_line_prints_the_verdict(solution_file):
    result = subprocess.run(
        [sys.executable, "judge.py", str(solution_file(CORRECT)), "problems/sum"],
        cwd=ROOT, capture_output=True, text=True,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.startswith("Accepted\n")
