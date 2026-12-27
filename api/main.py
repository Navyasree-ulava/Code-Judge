"""The web API. Start it with: uvicorn api.main:app"""

import logging
from datetime import date, datetime, timedelta, timezone
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from redis import Redis, RedisError
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from api.database import get_session
from api.models import POINTS, Problem, Submission, User
from api.queue import connect, enqueue
from api.schemas import (
    ActiveDay,
    Credentials,
    LanguageInfo,
    LevelProgress,
    ProblemDetail,
    ProblemListItem,
    Profile,
    SampleTest,
    SubmissionCreate,
    SubmissionCreated,
    SubmissionResult,
    SubmissionSummary,
    Token,
    UserInfo,
)
from api.security import create_token, hash_password, password_matches, read_token
from languages import LANGUAGES

SUBMISSIONS_PER_MINUTE = 10
SAMPLE_RUNS_PER_MINUTE = 20
AUTH_ATTEMPTS_PER_MINUTE = 20
HISTORY_PAGE_SIZE = 50

# Trying the examples is not submitting, so history, points and counts skip it.
REALLY_SUBMITTED = Submission.samples_only.is_(False)

app = FastAPI(title="Code Judge")
bearer = HTTPBearer(auto_error=False)  # reads "Authorization: Bearer <token>"
logger = logging.getLogger(__name__)
queue = connect(timeout=1)  # short, so a broken queue cannot slow the API much


def get_queue() -> Redis:
    return queue


DatabaseSession = Annotated[Session, Depends(get_session)]
Queue = Annotated[Redis, Depends(get_queue)]


def get_visitor(
    session: DatabaseSession,
    header: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> User | None:
    """Authentication: work out who is calling from their token, if anyone."""
    user_id = read_token(header.credentials) if header else None
    return session.get(User, user_id) if user_id is not None else None


Visitor = Annotated[User | None, Depends(get_visitor)]


def get_current_user(user: Visitor) -> User:
    """For pages that need a login."""
    if user is None:
        raise HTTPException(401, "Please log in", {"WWW-Authenticate": "Bearer"})
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def too_many_requests() -> HTTPException:
    return HTTPException(429, "Too many requests, wait a minute", {"Retry-After": "60"})


def limit_auth_attempts(request: Request, redis: Queue) -> None:
    """Slow down password guessing by counting each address's attempts in Redis."""
    key = f"auth-attempts:{request.client.host}"
    try:
        with redis.pipeline() as pipe:
            pipe.incr(key)
            pipe.expire(key, 60, nx=True)  # the count disappears after a minute
            attempts, _ = pipe.execute()
    except RedisError:
        logger.warning("redis is down, login attempts are not being limited")
        return
    if attempts > AUTH_ATTEMPTS_PER_MINUTE:
        raise too_many_requests()


def limit_submissions(session: Session, user: User, samples_only: bool) -> None:
    """Counted in PostgreSQL, so the limit holds even while Redis is down."""
    # Lock the user's row, so requests sent together are counted one by one.
    session.get(User, user.id, with_for_update=True, populate_existing=True)
    recent = session.scalar(
        select(func.count())
        .select_from(Submission)
        .where(
            Submission.user_id == user.id,
            Submission.samples_only == samples_only,  # each kind has its own limit
            Submission.created_at > datetime.now(timezone.utc) - timedelta(minutes=1),
        )
    )
    if recent >= (SAMPLE_RUNS_PER_MINUTE if samples_only else SUBMISSIONS_PER_MINUTE):
        raise too_many_requests()


@app.post(
    "/auth/register",
    status_code=201,
    response_model=UserInfo,
    dependencies=[Depends(limit_auth_attempts)],
)
def register(body: Credentials, session: DatabaseSession):
    user = User(email=body.email, password_hash=hash_password(body.password))
    session.add(user)
    try:
        session.commit()
    except IntegrityError:  # the database refuses a second user with this email
        raise HTTPException(409, "This email is already registered") from None
    return user


@app.post("/auth/login", dependencies=[Depends(limit_auth_attempts)])
def login(body: Credentials, session: DatabaseSession) -> Token:
    user = session.scalar(select(User).where(User.email == body.email))
    if not password_matches(user.password_hash if user else None, body.password):
        # The same answer for both cases, so it does not reveal who has an account.
        raise HTTPException(401, "Wrong email or password")
    return Token(access_token=create_token(user.id))


def find_problem(session: Session, slug: str) -> Problem:
    problem = session.scalar(select(Problem).where(Problem.slug == slug))
    if problem is None:
        raise HTTPException(404, "Problem not found")
    return problem


@app.get("/languages")
def list_languages() -> list[LanguageInfo]:
    return [
        LanguageInfo(id=id, name=language.name, editor=language.editor, starter=language.starter)
        for id, language in LANGUAGES.items()
    ]


def solved_problem_ids(session: Session, user: User) -> set[int]:
    return set(
        session.scalars(
            select(Submission.problem_id).where(
                Submission.user_id == user.id,
                Submission.verdict == "Accepted",
                REALLY_SUBMITTED,
            )
        )
    )


@app.get("/problems")
def list_problems(session: DatabaseSession, user: Visitor) -> list[ProblemListItem]:
    solved, tried = set(), set()
    if user is not None:
        solved = solved_problem_ids(session, user)
        tried = set(
            session.scalars(
                select(Submission.problem_id).where(
                    Submission.user_id == user.id, REALLY_SUBMITTED
                )
            )
        )
    # For each problem, how many submissions were judged and how many were right.
    counts = {
        problem_id: (total, accepted)
        for problem_id, total, accepted in session.execute(
            select(
                Submission.problem_id,
                func.count(),
                func.count().filter(Submission.verdict == "Accepted"),
            )
            .where(
                Submission.status == "done",
                Submission.verdict != "System Error",
                REALLY_SUBMITTED,
            )
            .group_by(Submission.problem_id)
        )
    }

    items = []
    for problem in session.scalars(select(Problem)):
        total, accepted = counts.get(problem.id, (0, 0))
        items.append(
            ProblemListItem(
                slug=problem.slug,
                title=problem.title,
                difficulty=problem.difficulty,
                points=problem.points,
                progress=(
                    "solved" if problem.id in solved
                    else "attempted" if problem.id in tried
                    else None
                ),
                submissions=total,
                accepted_percent=round(100 * accepted / total) if total else None,
            )
        )
    return sorted(items, key=lambda item: (item.points, item.title))  # easy ones first


@app.get("/problems/{slug}")
def get_problem(slug: str, session: DatabaseSession) -> ProblemDetail:
    problem = find_problem(session, slug)
    return ProblemDetail(
        slug=problem.slug,
        title=problem.title,
        difficulty=problem.difficulty,
        points=problem.points,
        statement=problem.statement,
        time_limit_ms=problem.time_limit_ms,
        memory_limit_mb=problem.memory_limit_mb,
        samples=[
            SampleTest.model_validate(test) for test in problem.test_cases if test.is_sample
        ],
    )


@app.post("/submissions", status_code=201, response_model=SubmissionCreated)
def create_submission(
    body: SubmissionCreate, session: DatabaseSession, queue: Queue, user: CurrentUser
):
    problem = find_problem(session, body.problem_slug)
    limit_submissions(session, user, body.samples_only)
    submission = Submission(
        user_id=user.id,
        problem=problem,
        language=body.language,
        source_code=body.source_code,
        samples_only=body.samples_only,
    )
    session.add(submission)
    session.commit()  # saved before queueing, so it is never lost
    try:
        enqueue(queue, submission.id)
        submission.enqueued_at = datetime.now(timezone.utc)
        session.commit()
    except RedisError:
        # Not fatal: a worker finds unqueued submissions and queues them later.
        logger.warning("queue is down, submission %s will be queued later", submission.id)
    return submission


@app.get("/submissions", response_model=list[SubmissionSummary])
def list_submissions(
    session: DatabaseSession,
    user: CurrentUser,
    before: int | None = None,
    problem: str | None = None,
):
    """My newest submissions. For the next page, pass the last ID as `before`."""
    query = (
        select(Submission)
        .where(Submission.user_id == user.id, REALLY_SUBMITTED)
        .options(joinedload(Submission.problem))
        .order_by(Submission.id.desc())
        .limit(HISTORY_PAGE_SIZE)
    )
    if before is not None:
        query = query.where(Submission.id < before)
    if problem is not None:
        query = query.where(Submission.problem.has(slug=problem))
    return session.scalars(query).all()


@app.get("/submissions/{submission_id}", response_model=SubmissionResult)
def get_submission(submission_id: int, session: DatabaseSession, user: CurrentUser):
    submission = session.get(Submission, submission_id)
    # Authorization: someone else's submission looks exactly like a missing one.
    if submission is None or submission.user_id != user.id:
        raise HTTPException(404, "Submission not found")
    return submission


@app.get("/profile")
def get_profile(
    session: DatabaseSession,
    user: CurrentUser,
    # The browser's time zone, so that "today" is the user's day and not London's.
    utc_offset: Annotated[int, Query(ge=-14 * 60, le=14 * 60)] = 0,
) -> Profile:
    offset = timedelta(minutes=utc_offset)
    today = (datetime.now(timezone.utc) + offset).date()

    solved = solved_problem_ids(session, user)
    problems = session.scalars(select(Problem)).all()
    submissions, accepted = session.execute(
        select(func.count(), func.count().filter(Submission.verdict == "Accepted")).where(
            Submission.user_id == user.id, REALLY_SUBMITTED
        )
    ).one()
    day = func.date(func.timezone("UTC", Submission.created_at) + offset)
    active_days = [
        ActiveDay(day=active_day, submissions=count)
        for active_day, count in session.execute(
            select(day, func.count())
            .where(
                Submission.user_id == user.id,
                REALLY_SUBMITTED,
                day > today - timedelta(days=371),
            )
            .group_by(day)
            .order_by(day)
        )
    ]
    return Profile(
        email=user.email,
        points=sum(problem.points for problem in problems if problem.id in solved),
        levels=[
            LevelProgress(
                level=level,
                solved=sum(p.difficulty == level and p.id in solved for p in problems),
                total=sum(p.difficulty == level for p in problems),
            )
            for level in POINTS
        ],
        submissions=submissions,
        accepted=accepted,
        streak=count_streak({active.day for active in active_days}, today),
        today=today,
        active_days=active_days,
    )


def count_streak(days: set[date], today: date) -> int:
    """Days in a row. Today is not over, so an empty today does not end a streak."""
    day = today if today in days else today - timedelta(days=1)
    streak = 0
    while day in days:
        streak += 1
        day -= timedelta(days=1)
    return streak
