from datetime import datetime
from typing import Generic, TypeVar

from pydantic import BaseModel, ConfigDict, Field


class APIError(BaseModel):
    code: str
    message: str
    request_id: str
    details: dict[str, object] = Field(default_factory=dict)


class ErrorResponse(BaseModel):
    error: APIError


class TenantContext(BaseModel):
    model_config = ConfigDict(frozen=True)

    tenant_id: str
    is_demo: bool = False
    source: str = "supabase"


class HealthResponse(BaseModel):
    status: str
    service: str
    version: str


class Customer(BaseModel):
    id: str
    name: str
    status: str
    industry: str
    health_score: int = Field(ge=0, le=100)


class Task(BaseModel):
    id: str
    title: str
    status: str
    priority: str
    assignee: str
    due_at: datetime


class OverviewResponse(BaseModel):
    tenant: TenantContext
    metrics: dict[str, int]
    focus: list[str]


class MeResponse(BaseModel):
    user_id: str
    display_name: str
    role: str
    tenant: TenantContext


T = TypeVar("T")


class CollectionResponse(BaseModel, Generic[T]):
    items: list[T]
    count: int
    tenant: TenantContext


class Workspace(BaseModel):
    id: str
    name: str
    slug: str


class Channel(BaseModel):
    id: str
    name: str
    channel_type: str = "public"
    description: str | None = None


class Message(BaseModel):
    id: str
    channel_id: str
    sender_id: str
    sender_name: str
    body: str
    created_at: datetime


class MessageCreate(BaseModel):
    body: str = Field(min_length=1, max_length=4000)


class CalendarEvent(BaseModel):
    id: str
    title: str
    starts_at: datetime
    ends_at: datetime
    location: str | None = None
    provider: str = "internal"


class Integration(BaseModel):
    provider: str
    status: str
    account_label: str | None = None
    scopes: list[str] = Field(default_factory=list)
