"""Run one untrusted Python file inside a fresh, locked-down Docker container."""

import json
import math
import subprocess
import tempfile
import threading
import time
import uuid
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

IMAGE = "python:3.12-slim"
LABEL = "code-judge"
KILLED = 137  # exit code of a program that was force-killed
NEVER_STARTED = "0001-01-01T00:00:00Z"  # Docker's placeholder for "no start time"

TIME_LIMIT_SECONDS = 2.0  # of CPU time, unless the problem says otherwise
# CPU time only counts while the program computes, so a busy machine is not the
# user's problem. The clock limit is for programs that wait or sleep forever.
CLOCK_LIMIT_FACTOR = 3
MEMORY_LIMIT_MB = 256  # the same
STARTUP_LIMIT_SECONDS = 30.0  # for Docker to get the container running
OUTPUT_LIMIT_BYTES = 1024 * 1024  # stdout and stderr together
DOCKER_COMMAND_SECONDS = 30.0  # for helper commands such as kill and inspect
STALE_CONTAINER_SECONDS = 300  # far longer than any container should live


class SandboxError(Exception):
    """Docker itself failed. This is our fault, not the user's."""


@dataclass
class RunResult:
    stdout: str
    stderr: str
    exit_code: int
    runtime_ms: int
    timed_out: bool
    clock_ran_out: bool  # timed out by the clock, not by computing too much
    oom_killed: bool
    output_exceeded: bool


class OutputCollector:
    """Reads stdout and stderr as they arrive, keeping at most `limit` bytes."""

    def __init__(self, limit: int):
        self.remaining = limit
        self.lock = threading.Lock()  # two reader threads share `remaining`
        self.exceeded = threading.Event()

    def read(self, stream, kept: bytearray) -> None:
        while chunk := stream.read1(65536):
            with self.lock:
                kept += chunk[: self.remaining]
                if len(chunk) > self.remaining:
                    self.exceeded.set()
                self.remaining = max(0, self.remaining - len(chunk))
            # Past the limit we keep reading but throw the data away.


def create_command(name: str, solution: Path, time_limit: float, memory_mb: int) -> list[str]:
    return [
        "create",
        "--name", name,
        "--label", f"{LABEL}={int(time.time())}",  # creation time, for later cleanup
        "--interactive",  # connect stdin so the program can read the test input
        "--pull", "never",  # never download an image in the middle of judging
        "--log-driver", "none",  # do not also save the program's output to disk
        # Limits: how much it can use
        "--memory", f"{memory_mb}m",
        "--memory-swap", f"{memory_mb}m",  # memory + swap total, so equal means no swap
        "--cpus", "1",
        # Linux kills the program itself after this much CPU time (whole seconds).
        "--ulimit", f"cpu={math.ceil(time_limit)}",
        "--pids-limit", "64",
        # Isolation: what it can see and touch
        "--network", "none",
        "--ipc", "none",  # removes /dev/shm, which would be writable
        "--read-only",
        "--tmpfs", "/tmp:rw,noexec,nosuid,nodev,size=16m",
        "--mount", f"type=bind,source={solution},target=/sandbox/solution.py,readonly",
        # Privileges: what it is allowed to do
        "--user", "65534:65534",  # the powerless "nobody" user
        "--cap-drop", "ALL",
        "--security-opt", "no-new-privileges",
        IMAGE,
        "python", "/sandbox/solution.py",
    ]


def run_in_sandbox(
    solution: Path,
    stdin: str,
    time_limit: float = TIME_LIMIT_SECONDS,
    memory_mb: int = MEMORY_LIMIT_MB,
) -> RunResult:
    """Run the solution once and report what happened."""
    solution = solution.resolve(strict=True)
    name = f"{LABEL}-{uuid.uuid4().hex}"
    process = None
    try:
        created = docker(*create_command(name, solution, time_limit, memory_mb))
        if created.returncode != 0:
            raise SandboxError(f"container was not created: {error_text(created)}")

        process = subprocess.Popen(
            ["docker", "start", "--attach", "--interactive", name],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        # Threads, because each of these can block while we watch the clock.
        output = OutputCollector(OUTPUT_LIMIT_BYTES)
        stdout, stderr = bytearray(), bytearray()
        readers = [
            threading.Thread(target=output.read, args=(process.stdout, stdout), daemon=True),
            threading.Thread(target=output.read, args=(process.stderr, stderr), daemon=True),
        ]
        writer = threading.Thread(
            target=send_input, args=(process.stdin, stdin.encode()), daemon=True
        )
        for thread in [*readers, writer]:
            thread.start()

        clock_limit = time_limit * CLOCK_LIMIT_FACTOR
        killed_for_time = watch(name, process, output, clock_limit)
        for reader in readers:
            reader.join(DOCKER_COMMAND_SECONDS)
            if reader.is_alive():
                raise SandboxError("container output did not close")

        state = read_state(name)
        if state["StartedAt"] == NEVER_STARTED:
            raise SandboxError(f"container did not start: {stderr.decode(errors='replace')}")
        if state["Status"] != "exited":
            # Our docker command died early, so we do not know how the program did.
            raise SandboxError(f"container did not finish: {state['Status']}")
        runtime = runtime_seconds(state)
        # The CPU limit shows up as a forced kill that is not about memory.
        cpu_ran_out = (
            state["ExitCode"] == KILLED
            and not killed_for_time
            and not state["OOMKilled"]
            and runtime >= time_limit
        )
        clock_ran_out = not cpu_ran_out and (killed_for_time or runtime > clock_limit)
        return RunResult(
            stdout=stdout.decode(errors="replace"),
            stderr=stderr.decode(errors="replace"),
            exit_code=state["ExitCode"],
            runtime_ms=round(runtime * 1000),
            timed_out=cpu_ran_out or clock_ran_out,
            clock_ran_out=clock_ran_out,
            oom_killed=state["OOMKilled"],
            output_exceeded=output.exceeded.is_set(),
        )
    finally:
        # Runs even if something above raised an error.
        if process is not None and process.poll() is None:
            process.kill()
        remove_container(name)


def warm_up() -> None:
    """Run a tiny program, so Docker and Python are already loaded from disk.

    Otherwise the first user after a restart pays for that with their time limit.
    """
    with tempfile.TemporaryDirectory() as folder:
        solution = Path(folder) / "solution.py"
        solution.write_text("print('ready')")
        run_in_sandbox(solution, "", time_limit=STARTUP_LIMIT_SECONDS)


def watch(name: str, process, output: OutputCollector, clock_limit: float) -> bool:
    """Wait for the program to end, killing it if it breaks a limit.

    Returns True if we killed it for running too long.
    """
    launched = time.monotonic()
    started = None  # when we first saw the program running
    timed_out = False
    while process.poll() is None:
        now = time.monotonic()
        if started is None:
            if read_state(name)["StartedAt"] != NEVER_STARTED:
                started = time.monotonic()
            elif now - launched > STARTUP_LIMIT_SECONDS:
                raise SandboxError("container took too long to start")
        timed_out = started is not None and now - started > clock_limit
        if timed_out or output.exceeded.is_set():
            docker("kill", name)  # harmless if it has just finished by itself
            break
        output.exceeded.wait(0.05)  # a short nap that ends early on huge output
    try:
        process.wait(DOCKER_COMMAND_SECONDS)
    except subprocess.TimeoutExpired:
        raise SandboxError("container could not be stopped") from None
    return timed_out


def send_input(stream, data: bytes) -> None:
    try:
        stream.write(data)
        stream.close()
    except OSError:
        pass  # the program ended without reading all of its input


def docker(*args: str) -> subprocess.CompletedProcess:
    """Run a short Docker command that must not hang."""
    try:
        return subprocess.run(
            ["docker", *args], capture_output=True, timeout=DOCKER_COMMAND_SECONDS
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise SandboxError(f"docker {args[0]} failed: {error}") from error


def error_text(result: subprocess.CompletedProcess) -> str:
    return result.stderr.decode(errors="replace").strip()


def read_state(name: str) -> dict:
    """Ask Docker about the container: start time, exit code, OOMKilled..."""
    result = docker("inspect", "--format", "{{json .State}}", name)
    if result.returncode != 0:
        raise SandboxError(f"container could not be inspected: {error_text(result)}")
    return json.loads(result.stdout)


def runtime_seconds(state: dict) -> float:
    """Time the program ran, by Docker's clock, not counting container creation."""
    started = datetime.fromisoformat(state["StartedAt"])
    finished = datetime.fromisoformat(state["FinishedAt"])
    return (finished - started).total_seconds()


def remove_container(name: str) -> None:
    result = docker("rm", "--force", name)
    if result.returncode != 0 and "No such container" not in error_text(result):
        raise SandboxError(f"container was not removed: {error_text(result)}")


def remove_stale_containers() -> None:
    """Remove containers left behind by a worker that was killed mid-run."""
    result = docker(
        "ps", "--all", "--filter", f"label={LABEL}",
        "--format", '{{.Names}} {{.Label "' + LABEL + '"}}',
    )
    if result.returncode != 0:
        raise SandboxError(f"containers could not be listed: {error_text(result)}")
    for line in result.stdout.decode().splitlines():
        name, created = line.split()
        if time.time() - int(created) > STALE_CONTAINER_SECONDS:
            remove_container(name)
