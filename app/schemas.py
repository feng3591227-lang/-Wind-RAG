from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class KbCreate(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    description: str | None = Field(default=None, max_length=512)


class KbOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    description: str | None = None
    created_at: datetime
    doc_count: int = 0


class DocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    kb_id: int
    filename: str
    status: str
    error: str | None = None
    chunk_count: int
    created_at: datetime


class Citation(BaseModel):
    index: int
    doc_id: int
    filename: str
    seq: int
    score: float
    snippet: str


class ChatRequest(BaseModel):
    kb_id: int
    question: str = Field(min_length=1)
    session_id: int | None = None


class SessionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    kb_id: int
    title: str
    created_at: datetime


class MessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    session_id: int
    role: str
    content: str
    citations: list[Citation] | None = None
    created_at: datetime
