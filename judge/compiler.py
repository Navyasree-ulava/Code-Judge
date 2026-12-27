"""Turn source code into a program, inside the sandbox like everything else.

Compiling is also untrusted: a few lines of C++ can keep a compiler busy for
hours, fill the memory or produce a gigantic file.
"""

from pathlib import Path

from judge.sandbox import run_in_sandbox
from languages import Step

COMPILE_SECONDS = 20.0
COMPILE_MEMORY_MB = 512
PROGRAM_LIMIT_BYTES = 32 * 1024 * 1024
MESSAGE_LIMIT = 4000  # one mistake in C++ can produce pages of errors


class CompilationError(Exception):
    """The user's code did not compile. The text is safe to show them."""


def compile_solution(source: Path, step: Step, program: Path) -> None:
    """Compile `source` and write the result to `program`.

    The container cannot write to our disk. It sends the program through stdout.
    """
    for _ in range(2):  # again if only our machine was slow, as when judging
        result = run_in_sandbox(
            source, "", COMPILE_SECONDS, COMPILE_MEMORY_MB, step, PROGRAM_LIMIT_BYTES
        )
        if not result.clock_ran_out:
            break
    if result.output_exceeded:
        raise CompilationError("The compiled program is too large.")
    if result.oom_killed:
        raise CompilationError("Compiling used too much memory.")
    if result.timed_out:
        raise CompilationError("Compiling took too long.")
    if result.exit_code != 0:
        message = result.stderr.replace("/sandbox/", "").replace("\0", "")
        raise CompilationError(message[:MESSAGE_LIMIT] or "The compiler stopped unexpectedly.")
    program.write_bytes(result.raw_stdout)
    program.chmod(0o755)  # the sandbox's powerless user must be able to run it
