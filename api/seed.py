"""Copy problems from files into the database: python -m api.seed

Safe to run again: existing problems are updated, not duplicated.
"""

import json
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from api.database import SessionLocal
from api.models import Problem, TestCase
from judge.verdict import load_tests

PROBLEMS = Path(__file__).parent.parent / "problems"


def seed_problem(session: Session, folder: Path) -> None:
    info = json.loads((folder / "problem.json").read_text(encoding="utf-8"))
    problem = session.scalar(select(Problem).where(Problem.slug == folder.name))
    if problem is None:
        problem = Problem(slug=folder.name)
        session.add(problem)
    problem.title = info["title"]
    problem.difficulty = info["difficulty"]
    problem.time_limit_ms = info["time_limit_ms"]
    problem.memory_limit_mb = info["memory_limit_mb"]
    problem.statement = (folder / "statement.md").read_text(encoding="utf-8")

    problem.test_cases.clear()
    session.flush()  # delete the old tests before adding the new ones
    for position, test in enumerate(load_tests(folder), start=1):
        problem.test_cases.append(
            TestCase(
                position=position,
                input=test.input,
                expected_output=test.expected,
                is_sample=position <= info["sample_count"],
            )
        )


def main() -> None:
    with SessionLocal() as session:
        for file in sorted(PROBLEMS.glob("*/problem.json")):
            seed_problem(session, file.parent)
            print(f"seeded {file.parent.name}")
        session.commit()  # all problems are saved together, or none are


if __name__ == "__main__":
    main()
