import pytest

from judge.compare import outputs_match


@pytest.mark.parametrize(
    "actual, expected",
    [
        ("5\n", "5\n"),
        ("5", "5\n"),  # missing final newline
        ("5   \n", "5\n"),  # trailing spaces
        ("5\n\n\n", "5\n"),  # trailing blank lines
        ("1\r\n2\r\n", "1\n2\n"),  # Windows line endings
    ],
)
def test_harmless_differences_are_ignored(actual, expected):
    assert outputs_match(actual, expected)


@pytest.mark.parametrize(
    "actual, expected",
    [
        ("6\n", "5\n"),
        ("", "5\n"),
        (" 5\n", "5\n"),  # leading space matters
        ("1\n\n2\n", "1\n2\n"),  # blank line in the middle matters
        ("1 2\n", "1\n2\n"),
    ],
)
def test_real_differences_are_caught(actual, expected):
    assert not outputs_match(actual, expected)
