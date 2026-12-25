"""The web API. Start it with: uvicorn api.main:app"""

from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from api.database import get_session
from api.judging import judge_submission
from api.models import Problem, Submission
from api.schemas import (
    ProblemDetail,
    ProblemSummary,
    SampleTest,
    SubmissionCreate,
    SubmissionCreated,
    SubmissionResult,
)

app = FastAPI(title="Code Judge")
DatabaseSession = Annotated[Session, Depends(get_session)]


def find_problem(session: Session, slug: str) -> Problem:
    problem = session.scalar(select(Problem).where(Problem.slug == slug))
    if problem is None:
        raise HTTPException(404, "Problem not found")
    return problem


@app.get("/problems", response_model=list[ProblemSummary])
def list_problems(session: DatabaseSession):
    return session.scalars(select(Problem).order_by(Problem.id)).all()


@app.get("/problems/{slug}")
def get_problem(slug: str, session: DatabaseSession) -> ProblemDetail:
    problem = find_problem(session, slug)
    return ProblemDetail(
        slug=problem.slug,
        title=problem.title,
        difficulty=problem.difficulty,
        statement=problem.statement,
        time_limit_ms=problem.time_limit_ms,
        memory_limit_mb=problem.memory_limit_mb,
        samples=[
            SampleTest.model_validate(test) for test in problem.test_cases if test.is_sample
        ],
    )


@app.post("/submissions", status_code=201, response_model=SubmissionCreated)
def create_submission(body: SubmissionCreate, session: DatabaseSession):
    submission = Submission(
        problem=find_problem(session, body.problem_slug),
        language=body.language,
        source_code=body.source_code,
    )
    session.add(submission)
    session.commit()  # saved before judging, so it is never lost
    judge_submission(session, submission)  # TEMPORARY: the caller waits for this
    return submission


@app.get("/submissions/{submission_id}", response_model=SubmissionResult)
def get_submission(submission_id: int, session: DatabaseSession):
    submission = session.get(Submission, submission_id)
    if submission is None:
        raise HTTPException(404, "Submission not found")
    return submission
