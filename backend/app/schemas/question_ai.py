from datetime import datetime

from pydantic import BaseModel, Field


class QuestionAIChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)


class QuestionAIMessageOut(BaseModel):
    id: int
    role: str
    content: str
    created_at: datetime


class QuestionAIChatResponse(BaseModel):
    reply: str
    messages: list[QuestionAIMessageOut] = Field(default_factory=list)
