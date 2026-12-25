"""The exact JSON the API accepts and returns.

Only fields listed here ever leave the server, so hidden tests cannot leak
just because a table has a column for them.
"""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, field_validator

MAX_SOURCE_BYTES = 64 * 1024


class FromTable(BaseModel):
    model_config = ConfigDict(from_attributes=True)  # can be built from a table row


class ProblemSummary(FromTable):
    slug: str
    title: str
    difficulty: str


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


class SubmissionResult(FromTable):
    id: int
    language: str
    source_code: str
    status: str
    verdict: str | None
    failed_test: int | None
    runtime_ms: int | None
    created_at: datetime
    finished_at: datetime | None
