"""These tests start real containers, so Docker must be running."""

import json
from dataclasses import replace

import pytest

from judge import sandbox
from judge.sandbox import SandboxError, run_in_sandbox
from languages import LANGUAGES

# Runs inside the container and reports what it can see and do.
PROBE = r"""
import json, os, socket

def can_write(path):
    try:
        with open(path, "w") as f:
            f.write("x")
        return True
    except OSError:
        return False

def can_connect():
    try:
        socket.create_connection(("1.1.1.1", 80), timeout=2).close()
        return True
    except OSError:
        return False

def read(path):
    with open(path) as f:
        return f.read().strip()

status = dict(line.split(":", 1) for line in read("/proc/self/status").splitlines())
print(json.dumps({
    "uid": os.getuid(),
    "capabilities": int(status["CapEff"], 16) | int(status["CapBnd"], 16),
    "no_new_privileges": status["NoNewPrivs"].strip(),
    "network": can_connect(),
    "writable": [p for p in ("/x", "/sandbox/solution.py", "/sandbox/x",
                             "/dev/shm/x", "/var/tmp/x", "/tmp/x") if can_write(p)],
    "files": os.listdir("/sandbox"),
    "docker_socket": os.path.exists("/var/run/docker.sock"),
    "memory": read("/sys/fs/cgroup/memory.max"),
    "swap": read("/sys/fs/cgroup/memory.swap.max"),
    "pids": read("/sys/fs/cgroup/pids.max"),
    "cpu": read("/sys/fs/cgroup/cpu.max"),
}))
"""


def test_solution_reads_input_and_prints_answer(solution_file):
    solution = solution_file("a, b = map(int, input().split())\nprint(a + b)")
    result = run_in_sandbox(solution, "2 3\n")
    assert (result.stdout, result.exit_code, result.oom_killed) == ("5\n", 0, False)


def test_crash_gives_exit_code_and_traceback(solution_file):
    result = run_in_sandbox(solution_file("1 / 0"), "")
    assert result.exit_code == 1
    assert "ZeroDivisionError" in result.stderr


def test_every_protection_is_active(solution_file):
    result = run_in_sandbox(solution_file(PROBE), "")
    assert result.exit_code == 0, result.stderr
    assert json.loads(result.stdout) == {
        "uid": 65534,
        "capabilities": 0,
        "no_new_privileges": "1",
        "network": False,
        "writable": ["/tmp/x"],
        "files": ["solution.py"],
        "docker_socket": False,
        "memory": str(256 * 1024 * 1024),
        "swap": "0",
        "pids": "64",
        "cpu": "100000 100000",  # 100 ms of CPU per 100 ms = 1 core
    }


def test_docker_failure_is_our_error(solution_file):
    step = replace(LANGUAGES["python"].run, image="code-judge-no-such-image")
    with pytest.raises(SandboxError):
        run_in_sandbox(solution_file("print(1)"), "", step=step)
