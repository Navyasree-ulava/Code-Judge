"""Judge a solution: python judge.py solution.py problems/sum"""

import argparse
import sys
from pathlib import Path

# This finds the judge/ folder: Python prefers a package over a same-named file.
from judge.verdict import Verdict, judge, load_tests


def main() -> int:
    parser = argparse.ArgumentParser(description="Judge a Python solution.")
    parser.add_argument("solution", type=Path)
    parser.add_argument("problem", type=Path)
    args = parser.parse_args()

    if not args.solution.is_file():
        parser.error(f"solution not found: {args.solution}")
    try:
        tests = load_tests(args.problem)
    except (OSError, ValueError) as error:
        parser.error(f"cannot load problem: {error}")

    result = judge(args.solution, tests)
    print(result.verdict.value)
    if result.failed_test is not None:
        print(f"Failed on test {result.failed_test} of {len(tests)}")
    print(f"Slowest test: {result.runtime_ms} ms")
    if result.verdict in (Verdict.RUNTIME_ERROR, Verdict.SYSTEM_ERROR):
        print(result.detail[-2000:], file=sys.stderr)
    return 1 if result.verdict == Verdict.SYSTEM_ERROR else 0


if __name__ == "__main__":
    sys.exit(main())
