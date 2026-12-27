"""The programming languages users can choose.

To support another one, build an image for it and add an entry to LANGUAGES.
The API, the workers, the tests and the website all read this list.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Step:
    """One command run in the sandbox, with one file mounted inside it."""

    image: str
    file: str  # what the mounted file is called: /sandbox/<file>
    command: tuple[str, ...]
    tmp_mb: int = 16  # size of the writable /tmp


@dataclass(frozen=True)
class Language:
    name: str
    editor: str  # the code editor's name for it, for colouring
    starter: str  # a complete program that does nothing
    run: Step
    # Must print the finished program to stdout. Nothing is needed for Python.
    compile: Step | None = None


LANGUAGES = {
    "python": Language(
        name="Python 3",
        editor="python",
        starter="# Read the input with input() and print your answer.\n",
        run=Step("python:3.12-slim", "solution.py", ("python", "/sandbox/solution.py")),
    ),
    "cpp": Language(
        name="C++20",
        editor="cpp",
        starter="""#include <bits/stdc++.h>
using namespace std;

int main() {
    // Read the input with cin and print your answer with cout.
}
""",
        compile=Step(
            "code-judge-cpp",
            "main.cpp",
            (
                "sh", "-c",
                # -static puts the libraries inside the program, so it needs no others.
                "g++ -std=c++20 -O2 -static -s -o /tmp/program /sandbox/main.cpp"
                " && cat /tmp/program",
            ),
            tmp_mb=64,
        ),
        run=Step("code-judge-cpp", "program", ("/sandbox/program",)),
    ),
}
