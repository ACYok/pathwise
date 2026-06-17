from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


LearningGoalStatus = Literal["not_started", "in_progress", "completed"]


class LearningGoalCreate(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    note: str | None = Field(default=None, max_length=2000)
    deadline: datetime | None = None


class LearningGoalUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=300)
    note: str | None = Field(default=None, max_length=2000)
    status: LearningGoalStatus | None = None
    deadline: datetime | None = None
