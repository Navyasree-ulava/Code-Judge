"""The exact JSON the API accepts and returns.

Only fields listed here ever leave the server, so hidden tests cannot leak
just because a table has a column for them.
"""

import re
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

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


class ProblemSummary(FromTable):
    slug: str
    title: str
    difficulty: str


class ProblemListItem(ProblemSummary):
    progress: Literal["solved", "attempted"] | None  # None also when not logged in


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
    language: Literal["python"]
    source_code: str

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
    created_at: datetime


class SubmissionResult(SubmissionSummary):
    source_code: str
    failed_test: int | None
    finished_at: datetime | None
