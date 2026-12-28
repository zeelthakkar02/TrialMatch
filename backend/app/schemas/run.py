"""The shape of run requests and responses."""

from datetime import datetime
from typing import Annotated, Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.db.models import RunStatus

ShortText = Annotated[str, StringConstraints(min_length=1, max_length=100)]


class Question(BaseModel):
    id: str
    text: str
    options: list[str]


class ResumeRequest(BaseModel):
    """One answer per question ID."""

    answers: dict[ShortText, ShortText] = Field(min_length=1, max_length=5)


class RunResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    status: RunStatus
    current_step: str | None
    progress_pct: int
    questions: list[Question] | None
    result: dict[str, Any] | None
    error_code: str | None
    error_message: str | None
    created_at: datetime
    completed_at: datetime | None
