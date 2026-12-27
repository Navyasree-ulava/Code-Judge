"""The exact JSON the API accepts and returns.

Only fields listed here ever leave the server, so hidden tests cannot leak
just because a table has a column for them.
"""

import re
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from languages import LANGUAGES

MAX_SOURCE_BYTES = 64 * 1024


class FromTable(BaseModel):
    model_config = ConfigDict(from_attributes=True)  # can be built from a table row


class Credentials(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(min_length=8, max_length=128)

    @field_validator("email")
    @classmethod
    def clean_email(cls, email: str) -> str:
        email = email.strip().lower()  # so A@x.com and a@x.com are one account
        if not re.fullmatch(r"[^@\s\x00-\x1f]+@[^@\s\x00-\x1f]+\.[^@\s\x00-\x1f]+", email):
            raise ValueError("not a valid email address")
        return email


class UserInfo(FromTable):
    id: int
    email: str


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


class LanguageInfo(FromTable):
    id: str
    name: str
    editor: str
    starter: str


class ProblemSummary(FromTable):
    slug: str
    title: str
    difficulty: str
    points: int


class ProblemListItem(ProblemSummary):
    progress: Literal["solved", "attempted"] | None  # None also when not logged in
    submissions: int  # by everyone
    accepted_percent: int | None  # None when there are no submissions


class SampleTest(FromTable):
    input: str
    expected_output: str


class ProblemDetail(ProblemSummary):
    statement: str
    time_limit_ms: int
    memory_limit_mb: int
    samples: list[SampleTest]


class SubmissionCreate(BaseModel):
    problem_slug: str
    language: str
    source_code: str
    samples_only: bool = False  # try the examples without submitting

    @field_validator("language")
    @classmethod
    def check_language(cls, language: str) -> str:
        if language not in LANGUAGES:
            raise ValueError("this language is not supported")
        return language

    @field_validator("source_code")
    @classmethod
    def check_source(cls, code: str) -> str:
        if len(code.encode()) > MAX_SOURCE_BYTES:
            raise ValueError("source code is larger than 64 KB")
        if "\0" in code:
            raise ValueError("source code contains a NUL character")  # Postgres rejects it
        return code


class SubmissionCreated(FromTable):
    id: int


class SubmissionSummary(FromTable):
    id: int
    problem_slug: str
    problem_title: str
    language: str
    status: str
    verdict: str | None
    runtime_ms: int | None
    passed_tests: int | None
    total_tests: int | None
    created_at: datetime


class SampleResult(BaseModel):
    verdict: str
    output: str
    error: str
    runtime_ms: int


class SubmissionResult(SubmissionSummary):
    source_code: str
    samples_only: bool
    sample_results: list[SampleResult] | None
    failed_test: int | None
    compile_error: str | None
    finished_at: datetime | None


class LevelProgress(BaseModel):
    level: str
    solved: int
    total: int


class ActiveDay(BaseModel):
    day: date
    submissions: int


class Profile(BaseModel):
    email: str
    points: int
    levels: list[LevelProgress]
    submissions: int
    accepted: int
    streak: int  # days in a row, up to today or yesterday
    today: date
    active_days: list[ActiveDay]  # in the last year, oldest first
