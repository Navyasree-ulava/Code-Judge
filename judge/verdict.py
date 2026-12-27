"""Run a solution against a problem's tests and decide the verdict."""

from dataclasses import dataclass
from enum import Enum
from pathlib import Path

from judge.compare import outputs_match
from judge.sandbox import (
    MEMORY_LIMIT_MB,
    TIME_LIMIT_SECONDS,
    RunResult,
    SandboxError,
    run_in_sandbox,
)


class Verdict(str, Enum):
    ACCEPTED = "Accepted"
    WRONG_ANSWER = "Wrong Answer"
    TIME_LIMIT = "Time Limit Exceeded"
    MEMORY_LIMIT = "Memory Limit Exceeded"
    OUTPUT_LIMIT = "Output Limit Exceeded"
    RUNTIME_ERROR = "Runtime Error"
    SYSTEM_ERROR = "System Error"


@dataclass
class TestCase:
    __test__ = False  # tells pytest this is not a test class

    input: str
    expected: str


@dataclass
class Judgement:
    verdict: Verdict
    failed_test: int | None = None  # counting from 1
    runtime_ms: int = 0  # the slowest test
    detail: str = ""


def load_tests(problem: Path) -> list[TestCase]:
    """Read tests/1.in + tests/1.out, tests/2.in + tests/2.out, ..."""
    inputs = sorted((problem / "tests").glob("*.in"), key=lambda path: int(path.stem))
    if not inputs:
        raise ValueError(f"no tests found in {problem}")
    return [
        TestCase(
            input=path.read_text(encoding="utf-8"),
            expected=path.with_suffix(".out").read_text(encoding="utf-8"),
        )
        for path in inputs
    ]


def decide(result: RunResult, expected: str) -> Verdict:
    """The order matters: a killed program also has a bad exit code and output."""
    if result.output_exceeded:
        return Verdict.OUTPUT_LIMIT
    if result.oom_killed:
        return Verdict.MEMORY_LIMIT
    if result.timed_out:
        return Verdict.TIME_LIMIT
    if result.exit_code != 0:
        return Verdict.RUNTIME_ERROR
    if not outputs_match(result.stdout, expected):
        return Verdict.WRONG_ANSWER
    return Verdict.ACCEPTED


def judge(
    solution: Path,
    tests: list[TestCase],
    time_limit: float = TIME_LIMIT_SECONDS,
    memory_mb: int = MEMORY_LIMIT_MB,
) -> Judgement:
    slowest = 0
    for number, test in enumerate(tests, start=1):
        try:
            result = run_in_sandbox(solution, test.input, time_limit, memory_mb)
            if result.clock_ran_out:
                # It hardly computed, so the program is sleeping or our machine is
                # slow. A second run tells which: a sleeping program fails again.
                result = run_in_sandbox(solution, test.input, time_limit, memory_mb)
        except SandboxError as error:
            return Judgement(Verdict.SYSTEM_ERROR, number, slowest, str(error))
        slowest = max(slowest, result.runtime_ms)
        verdict = decide(result, test.expected)
        if verdict != Verdict.ACCEPTED:
            return Judgement(verdict, number, slowest, result.stderr)
    return Judgement(Verdict.ACCEPTED, None, slowest)
