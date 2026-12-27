"""Database tables, written as Python classes."""

from datetime import datetime

from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
    ForeignKey,
    String,
    Text,
    UniqueConstraint,
    false,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from api.database import Base

POINTS = {"easy": 10, "medium": 20, "hard": 40}  # for solving a problem


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(254), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class Problem(Base):
    __tablename__ = "problems"

    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(100), unique=True)
    title: Mapped[str] = mapped_column(String(200))
    statement: Mapped[str] = mapped_column(Text)
    difficulty: Mapped[str] = mapped_column(String(20))
    time_limit_ms: Mapped[int]
    memory_limit_mb: Mapped[int]

    test_cases: Mapped[list["TestCase"]] = relationship(
        order_by="TestCase.position", cascade="all, delete-orphan"
    )

    @property
    def points(self) -> int:
        return POINTS[self.difficulty]


class TestCase(Base):
    __test__ = False  # tells pytest this is not a test class
    __tablename__ = "test_cases"
    __table_args__ = (UniqueConstraint("problem_id", "position"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    problem_id: Mapped[int] = mapped_column(ForeignKey("problems.id"))
    position: Mapped[int]
    input: Mapped[str] = mapped_column(Text)
    expected_output: Mapped[str] = mapped_column(Text)
    is_sample: Mapped[bool]


class Submission(Base):
    __tablename__ = "submissions"
    __table_args__ = (
        CheckConstraint("status IN ('queued', 'running', 'done')", name="valid_status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    problem_id: Mapped[int] = mapped_column(ForeignKey("problems.id"), index=True)
    language: Mapped[str] = mapped_column(String(20))
    source_code: Mapped[str] = mapped_column(Text)
    # A try on the examples, made before submitting. It never counts for anything.
    samples_only: Mapped[bool] = mapped_column(default=False, server_default=false())
    status: Mapped[str] = mapped_column(String(20), default="queued")
    # When its ID was last put on the queue. Empty means it still has to be.
    enqueued_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # How many times a worker has started judging it.
    attempts: Mapped[int] = mapped_column(default=0, server_default="0")
    verdict: Mapped[str | None] = mapped_column(String(50))
    failed_test: Mapped[int | None]
    passed_tests: Mapped[int | None]
    total_tests: Mapped[int | None]
    # What the program printed for each example. Only filled in for samples_only.
    sample_results: Mapped[list[dict] | None] = mapped_column(JSON(none_as_null=True))
    runtime_ms: Mapped[int | None]
    compile_error: Mapped[str | None] = mapped_column(Text)  # the compiler's message
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    problem: Mapped[Problem] = relationship()

    @property
    def problem_slug(self) -> str:
        return self.problem.slug

    @property
    def problem_title(self) -> str:
        return self.problem.title
