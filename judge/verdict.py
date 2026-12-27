"""Run a solution against a problem's tests and decide the verdict."""

import logging
import tempfile
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path

from judge.compare import outputs_match
from judge.compiler import CompilationError, compile_solution
from judge.sandbox import (
    MEMORY_LIMIT_MB,
    TIME_LIMIT_SECONDS,
    RunResult,
    SandboxError,
    run_in_sandbox,
)
from languages import LANGUAGES, Language, Step

KEPT_OUTPUT = 4000  # characters of output remembered for each test

logger = logging.getLogger("judge")


class Verdict(str, Enum):
    ACCEPTED = "Accepted"
    WRONG_ANSWER = "Wrong Answer"
    TIME_LIMIT = "Time Limit Exceeded"
    MEMORY_LIMIT = "Memory Limit Exceeded"
    OUTPUT_LIMIT = "Output Limit Exceeded"
    RUNTIME_ERROR = "Runtime Error"
    COMPILATION_ERROR = "Compilation Error"
    SYSTEM_ERROR = "System Error"


@dataclass
class TestCase:
    __test__ = False  # tells pytest this is not a test class

    input: str
    expected: str


@dataclass
class TestResult:
    __test__ = False

    verdict: Verdict
    output: str
    error: str
    runtime_ms: int


@dataclass
class Judgement:
    verdict: Verdict
    failed_test: int | None = None  # counting from 1
    runtime_ms: int = 0  # the slowest test
    detail: str = ""  # for us, except the compiler's message, which users see
    results: list[TestResult] = field(default_factory=list)  # of the tests that ran

    @property
    def passed(self) -> int:
        return sum(result.verdict == Verdict.ACCEPTED for result in self.results)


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
    language: Language = LANGUAGES["python"],
    run_all: bool = False,
) -> Judgement:
    """Compile the solution if its language needs that, then run the tests.

    It stops at the first failed test, unless `run_all` is set.
    """
    if language.compile is None:
        return run_tests(solution, tests, time_limit, memory_mb, language.run, run_all)
    with tempfile.TemporaryDirectory() as folder:
        program = Path(folder) / "program"
        try:
            compile_solution(solution, language.compile, program)  # once, not per test
        except CompilationError as error:
            return Judgement(Verdict.COMPILATION_ERROR, detail=str(error))
        except SandboxError as error:
            return Judgement(Verdict.SYSTEM_ERROR, detail=str(error))
        return run_tests(program, tests, time_limit, memory_mb, language.run, run_all)


def run_tests(
    program: Path,
    tests: list[TestCase],
    time_limit: float,
    memory_mb: int,
    step: Step,
    run_all: bool,
) -> Judgement:
    judgement = Judgement(Verdict.ACCEPTED)
    for number, test in enumerate(tests, start=1):
        try:
            result = run_in_sandbox(program, test.input, time_limit, memory_mb, step)
            if result.clock_ran_out:
                # It hardly computed, so the program is sleeping or our machine is
                # slow. A second run tells which: a sleeping program fails again.
                result = run_in_sandbox(program, test.input, time_limit, memory_mb, step)
        except SandboxError as error:
            return Judgement(Verdict.SYSTEM_ERROR, number, judgement.runtime_ms, str(error))
        judgement.runtime_ms = max(judgement.runtime_ms, result.runtime_ms)
        verdict = decide(result, test.expected)
        judgement.results.append(
            TestResult(
                verdict, shorten(result.stdout), shorten(result.stderr), result.runtime_ms
            )
        )
        if verdict != Verdict.ACCEPTED and judgement.failed_test is None:
            judgement.verdict = verdict
            judgement.failed_test = number
            judgement.detail = result.stderr
            if not run_all:
                break
    return judgement


def shorten(text: str) -> str:
    text = text.replace("\0", "\ufffd")  # PostgreSQL cannot store this character
    return text if len(text) <= KEPT_OUTPUT else text[:KEPT_OUTPUT] + "\n... (cut off here)"


def warm_up() -> None:
    """Judge an empty program in every language, so Docker has them in memory.

    Otherwise the first user after a restart pays for that with their time limit.
    """
    for name, language in LANGUAGES.items():
        with tempfile.TemporaryDirectory() as folder:
            solution = Path(folder) / "solution"
            solution.write_text(language.starter)
            result = judge(solution, [TestCase("", "")], language=language)
        if result.verdict != Verdict.ACCEPTED:
            logger.error("%s is not working: %s %s", name, result.verdict.value, result.detail)
