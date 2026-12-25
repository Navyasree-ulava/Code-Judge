"""Helpers shared by every test file."""

import subprocess
import uuid

import pytest

from judge import sandbox


@pytest.fixture
def no_containers_left_behind(monkeypatch):
    """Fail the test if any container it created still exists afterwards."""
    # A unique label, so test files running at the same time do not clash.
    label = f"code-judge-test-{uuid.uuid4().hex[:8]}"
    monkeypatch.setattr(sandbox, "LABEL", label)
    yield
    leftovers = subprocess.run(
        ["docker", "ps", "-aq", "--filter", f"label={label}"],
        capture_output=True, text=True, check=True,
    )
    assert leftovers.stdout.split() == []


@pytest.fixture
def solution_file(tmp_path, no_containers_left_behind):
    def write(code):
        path = tmp_path / "solution.py"
        path.write_text(code)
        return path

    return write
