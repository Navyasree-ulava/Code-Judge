"""Hostile programs are contained. conftest.py also checks cleanup after each."""

from judge.sandbox import run_in_sandbox
from judge.verdict import TestCase, Verdict, judge


def verdict_of(solution, expected="safe\n"):
    return judge(solution, [TestCase("", expected)]).verdict


def test_memory_hog(solution_file):
    code = "data = []\nwhile True: data.append(bytearray(10_000_000))"
    assert verdict_of(solution_file(code)) == Verdict.MEMORY_LIMIT


def test_huge_output(solution_file):
    code = "while True: print('x' * 10_000)"
    assert verdict_of(solution_file(code)) == Verdict.OUTPUT_LIMIT


def test_fork_bomb_that_never_gives_up(solution_file):
    code = """
import os
while True:
    try:
        os.fork()
    except OSError:
        pass
"""
    assert verdict_of(solution_file(code)) == Verdict.TIME_LIMIT


def test_process_count_is_capped(solution_file):
    code = """
import os, time
children = 0
try:
    while children < 200:
        if os.fork() == 0:
            time.sleep(60)
        children += 1
except BlockingIOError:
    print(children)
"""
    result = run_in_sandbox(solution_file(code), "")
    assert result.stdout == "63\n", result.stderr  # 63 children + the parent = 64


def test_network_access(solution_file):
    code = """
import socket
try:
    socket.create_connection(("1.1.1.1", 80), timeout=1)
    print("connected")
except OSError as error:
    print("safe" if error.errno == 101 else error)  # 101: network unreachable
"""
    assert verdict_of(solution_file(code)) == Verdict.ACCEPTED


def test_writing_files(solution_file):
    code = """
blocked = 0
for path in ("/evil", "/etc/passwd", "/sandbox/solution.py", "/usr/evil"):
    try:
        open(path, "w")
        print("wrote", path)
    except OSError:
        blocked += 1
print("safe" if blocked == 4 else blocked)
"""
    solution = solution_file(code)
    assert verdict_of(solution) == Verdict.ACCEPTED
    assert solution.read_text() == code  # our copy is untouched


def test_filling_tmp_is_capped(solution_file):
    code = """
written = 0
try:
    with open("/tmp/big", "wb", buffering=0) as f:
        while written < 100 * 2**20:
            written += f.write(bytes(2**20))
except OSError:
    pass
print("safe" if written <= 16 * 2**20 else written)
"""
    assert verdict_of(solution_file(code)) == Verdict.ACCEPTED


def test_expected_output_is_not_in_the_container(solution_file):
    code = """
import os
found = [f for folder, _, files in os.walk("/sandbox") for f in files]
print("safe" if found == ["solution.py"] else found)
"""
    assert verdict_of(solution_file(code)) == Verdict.ACCEPTED
