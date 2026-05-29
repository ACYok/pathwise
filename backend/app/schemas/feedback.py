"""反馈相关 Pydantic Schema。"""

from pydantic import BaseModel


class FeedbackEventResponse(BaseModel):
    id: int
    event_type: str
    source_data: dict | None = None
    result_data: dict | None = None
    created_at: str

    class Config:
        from_attributes = True
