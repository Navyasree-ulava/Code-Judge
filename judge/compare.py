"""Decide whether a program's output matches the expected output."""


def normalize(text: str) -> list[str]:
    """Split into lines, dropping trailing spaces and trailing blank lines."""
    # Windows ends lines with \r\n and Linux with \n, so \r is stripped too.
    lines = [line.rstrip(" \t\r") for line in text.split("\n")]
    while lines and lines[-1] == "":
        lines.pop()
    return lines


def outputs_match(actual: str, expected: str) -> bool:
    return normalize(actual) == normalize(expected)
