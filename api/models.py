from datetime import datetime
from enum import StrEnum
from uuid import UUID

from pydantic import BaseModel, Field


class JobStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


class JobCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    duration_ms: int = Field(default=1000, ge=0, le=30_000)
    should_fail: bool = False


class Job(JobCreate):
    id: UUID
    status: JobStatus
    created_at: datetime
    finished_at: datetime | None = None
    error: str | None = None
