"""Ordinary solutions to problems/sum get the right verdicts."""

import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import pytest

from judge import verdict as verdict_module
from judge.sandbox import RunResult
from judge.verdict import TestCase, Verdict, decide, judge, load_tests
from languages import LANGUAGES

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


SLOW = dict(stdout="", stderr="", exit_code=137, runtime_ms=12_000,
            timed_out=True, oom_killed=False, output_exceeded=False)
QUICK = {**SLOW, "stdout": "5", "exit_code": 0, "runtime_ms": 400, "timed_out": False}


@pytest.mark.parametrize(
    "runs, verdict",
    [
        # Our machine was slow once: not the user's fault.
        ([{**SLOW, "clock_ran_out": True}, {**QUICK, "clock_ran_out": False}], Verdict.ACCEPTED),
        # Too slow both times: the program really is waiting or sleeping.
        ([{**SLOW, "clock_ran_out": True}] * 2, Verdict.TIME_LIMIT),
        # Used up its computing time: no second chance needed.
        ([{**SLOW, "clock_ran_out": False}], Verdict.TIME_LIMIT),
    ],
    ids=["slow-machine", "sleeping", "computing"],
)
def test_only_clock_timeouts_get_a_second_run(monkeypatch, runs, verdict):
    results = iter([RunResult(**run) for run in runs])
    monkeypatch.setattr(verdict_module, "run_in_sandbox", lambda *_: next(results))
    assert judge(Path("solution.py"), [TestCase("", "5")]).verdict == verdict
    assert next(results, None) is None  # every planned run was used


def test_all_tests_can_be_run_even_after_a_failure(solution_file):
    tests = [TestCase("", "no"), TestCase("", "5"), TestCase("", "no")]
    solution = solution_file("print(5)")
    result = judge(solution, tests, run_all=True)
    assert (result.failed_test, result.passed, len(result.results)) == (1, 1, 3)
    result = judge(solution, tests)
    assert (result.failed_test, result.passed, len(result.results)) == (1, 0, 1)


def test_long_and_strange_output_is_made_safe_to_store():
    assert verdict_module.shorten("a\0b") == "a\ufffdb"
    assert len(verdict_module.shorten("x" * 1_000_000)) < 5000


def test_docker_failure_is_system_error(solution_file):
    step = replace(LANGUAGES["python"].run, image="code-judge-no-such-image")
    language = replace(LANGUAGES["python"], run=step)
    result = judge(solution_file(CORRECT), load_tests(SUM), language=language)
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
                  timed_out=False, clock_ran_out=False, oom_killed=False, output_exceeded=False)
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
