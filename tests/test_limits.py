"""Time, output and memory limits. Docker must be running."""

import pytest

from judge import sandbox
from judge.sandbox import OUTPUT_LIMIT_BYTES, SandboxError, run_in_sandbox
from judge.verdict import Verdict, decide


def test_infinite_loop_is_stopped(solution_file):
    result = run_in_sandbox(solution_file("while True: pass"), "")
    assert decide(result, "") == Verdict.TIME_LIMIT
    assert result.exit_code == 137
    assert result.runtime_ms >= 2000


def test_sleeping_forever_is_stopped(solution_file):
    result = run_in_sandbox(solution_file("import time; time.sleep(60)"), "", time_limit=1)
    assert decide(result, "") == Verdict.TIME_LIMIT
    assert result.clock_ran_out
    assert result.runtime_ms >= 3000


def test_only_computing_uses_up_the_time_limit(solution_file):
    # Being slow without computing is what happens to everyone on a busy machine.
    code = "import time; time.sleep(1.5); print('ok')"
    result = run_in_sandbox(solution_file(code), "", time_limit=1)
    assert decide(result, "ok") == Verdict.ACCEPTED
    assert result.runtime_ms > 1000


def test_memory_hog_is_not_mistaken_for_a_timeout(solution_file):
    result = run_in_sandbox(solution_file("x = bytearray(10**9)"), "")
    assert result.exit_code == 137  # same code as the infinite loop
    # On a busy machine it can also pass the time limit, but memory killed it.
    assert decide(result, "") == Verdict.MEMORY_LIMIT


def test_program_within_the_limit_is_not_stopped(solution_file):
    result = run_in_sandbox(solution_file("import time; time.sleep(1); print('ok')"), "")
    assert (result.stdout, result.timed_out) == ("ok\n", False)
    assert 1000 <= result.runtime_ms < 2000


@pytest.mark.parametrize("stream", ["stdout", "stderr"])
def test_endless_output_is_stopped_and_capped(solution_file, stream):
    code = f"import sys\nwhile True: sys.{stream}.write('x' * 65536)"
    result = run_in_sandbox(solution_file(code), "")
    assert result.output_exceeded
    assert len(result.stdout) + len(result.stderr) == OUTPUT_LIMIT_BYTES


@pytest.mark.parametrize("extra, exceeded", [(0, False), (1, True)])
def test_output_limit_is_exact(solution_file, extra, exceeded):
    code = f"print('x' * {OUTPUT_LIMIT_BYTES + extra}, end='')"
    result = run_in_sandbox(solution_file(code), "")
    assert result.output_exceeded == exceeded
    assert len(result.stdout) == OUTPUT_LIMIT_BYTES


def test_ignoring_a_large_input_does_not_hang(solution_file):
    result = run_in_sandbox(solution_file("print('done')"), "x" * 5_000_000)
    assert (result.stdout, result.exit_code) == ("done\n", 0)


def test_warm_up_works_and_cleans_up(no_containers_left_behind):
    sandbox.warm_up()


def test_slow_container_start_is_our_error(solution_file, monkeypatch):
    monkeypatch.setattr(sandbox, "STARTUP_LIMIT_SECONDS", -1)
    monkeypatch.setattr(sandbox, "read_state", lambda name: {"StartedAt": sandbox.NEVER_STARTED})
    with pytest.raises(SandboxError, match="too long to start"):
        run_in_sandbox(solution_file("while True: pass"), "")
