from datetime import datetime, timezone
from uuid import UUID, uuid4

from sqlmodel import Field, SQLModel


class SourcingEvent(SQLModel, table=True):
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    title: str = Field(index=True, min_length=1, max_length=160)
    status: str = Field(default="draft", max_length=24)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc), index=True)


class SourcingEventCreate(SQLModel):
    title: str = Field(min_length=1, max_length=160)


class SourcingEventRead(SQLModel):
    id: UUID
    title: str
    status: str
    created_at: datetime


class HealthRead(SQLModel):
    status: str
    database: str
