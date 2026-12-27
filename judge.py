"""Judge a solution: python judge.py solution.py problems/sum"""

import argparse
import sys
from pathlib import Path

# This finds the judge/ folder: Python prefers a package over a same-named file.
from judge.verdict import Verdict, judge, load_tests
from languages import LANGUAGES

ENDINGS = {".py": "python", ".cpp": "cpp"}


def main() -> int:
    parser = argparse.ArgumentParser(description="Judge a solution file.")
    parser.add_argument("solution", type=Path)
    parser.add_argument("problem", type=Path)
    args = parser.parse_args()

    if not args.solution.is_file():
        parser.error(f"solution not found: {args.solution}")
    try:
        tests = load_tests(args.problem)
    except (OSError, ValueError) as error:
        parser.error(f"cannot load problem: {error}")

    language = ENDINGS.get(args.solution.suffix)
    if language is None:
        parser.error(f"the file must end in {' or '.join(ENDINGS)}")
    result = judge(args.solution, tests, language=LANGUAGES[language])
    print(result.verdict.value)
    print(f"Passed {result.passed} of {len(tests)} tests")
    if result.failed_test is not None:
        print(f"Failed on test {result.failed_test}")
    print(f"Slowest test: {result.runtime_ms} ms")
    if result.verdict in (Verdict.RUNTIME_ERROR, Verdict.COMPILATION_ERROR, Verdict.SYSTEM_ERROR):
        print(result.detail[-2000:], file=sys.stderr)
    return 1 if result.verdict == Verdict.SYSTEM_ERROR else 0


if __name__ == "__main__":
    sys.exit(main())
