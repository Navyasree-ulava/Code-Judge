"""Checks the problem files themselves. Our own solutions need no sandbox."""

import json
import subprocess
import sys

import pytest

from api.models import POINTS
from api.seed import PROBLEMS
from judge.compare import outputs_match
from judge.sandbox import OUTPUT_LIMIT_BYTES
from judge.verdict import load_tests


@pytest.mark.parametrize("folder", sorted(PROBLEMS.iterdir()), ids=lambda folder: folder.name)
def test_our_solution_passes(folder):
    info = json.loads((folder / "problem.json").read_text(encoding="utf-8"))
    tests = load_tests(folder)
    assert info["difficulty"] in POINTS
    assert 0 < info["sample_count"] < len(tests)  # some tests must stay hidden
    # Otherwise even a correct answer would get Output Limit Exceeded.
    assert max(len(test.expected) for test in tests) < OUTPUT_LIMIT_BYTES * 0.9
    for number, test in enumerate(tests, start=1):
        result = subprocess.run(
            [sys.executable, folder / "solution.py"],
            input=test.input, capture_output=True, text=True, timeout=30,
        )
        assert outputs_match(result.stdout, test.expected), f"test {number}: {result.stderr}"
