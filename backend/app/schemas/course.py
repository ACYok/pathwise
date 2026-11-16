"""课程相关请求模型。"""

from pydantic import BaseModel, Field


class CourseCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str | None = None
