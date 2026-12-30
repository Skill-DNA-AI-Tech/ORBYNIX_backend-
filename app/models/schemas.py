from datetime import datetime
from typing import Any, Generic, TypeVar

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


class ResolvedCard(BaseModel):
    key: str
    title: str
    description: str
    category: str
    route_web: str
    route_mobile: str
    sort_order: int
    is_enabled: bool
    can_view: bool
    can_create: bool
    can_edit: bool
    can_delete: bool


class AuthSignupRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=1, max_length=120)
    company_name: str = Field(min_length=1, max_length=160)
    business_model: str = Field(
        default="corporate_office",
        pattern="^(corporate_office|workshop_training|agency_services|retail_inventory|manufacturing|custom)$",
    )


class BootstrapWorkspaceRequest(BaseModel):
    company_name: str = Field(min_length=1, max_length=160)
    full_name: str | None = Field(default=None, max_length=120)
    business_model: str = Field(
        default="corporate_office",
        pattern="^(corporate_office|workshop_training|agency_services|retail_inventory|manufacturing|custom)$",
    )


class AuthLoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=128)


class AuthRefreshRequest(BaseModel):
    refresh_token: str = Field(min_length=1)


class AuthSessionResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int = 3600
    expires_at: int | None = None
    user_id: str
    email: str
    display_name: str
    is_super_admin: bool = False


class MeResponse(BaseModel):
    user_id: str
    email: str = ""
    display_name: str
    role: str
    department: str | None = None
    is_super_admin: bool = False
    company_name: str | None = None
    company_status: str | None = None
    business_model: str = "corporate_office"
    tenant: TenantContext | None = None
    allowed_cards: list[ResolvedCard] = Field(default_factory=list)


class Customer(BaseModel):
    id: str
    name: str
    status: str
    industry: str
    health_score: int = Field(ge=0, le=100)
    next_follow_up_at: datetime | None = None
    annual_value: float = 0


class CustomerCreate(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    industry: str = Field(default="General", min_length=1, max_length=100)
    status: str = Field(default="active", pattern="^(lead|qualified|active|at_risk|churned|inactive)$")
    health_score: int = Field(default=80, ge=0, le=100)
    next_follow_up_at: datetime | None = None
    annual_value: float = Field(default=0, ge=0)


class CustomerUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=160)
    industry: str | None = Field(default=None, min_length=1, max_length=100)
    status: str | None = Field(default=None, pattern="^(lead|qualified|active|at_risk|churned|inactive)$")
    health_score: int | None = Field(default=None, ge=0, le=100)
    next_follow_up_at: datetime | None = None
    annual_value: float | None = Field(default=None, ge=0)


class Task(BaseModel):
    id: str
    title: str
    description: str = ""
    status: str
    priority: str
    assignee: str
    due_at: datetime
    project_id: str | None = None
    customer_id: str | None = None
    channel_id: str | None = None
    source_message_id: str | None = None
    labels: list[str] = Field(default_factory=list)
    estimate_hours: float | None = None
    position: int = 0


class TaskCreate(BaseModel):
    title: str = Field(min_length=1, max_length=240)
    description: str = Field(default="", max_length=4000)
    status: str = Field(default="todo", pattern="^(todo|in_progress|blocked|done)$")
    priority: str = Field(default="medium", pattern="^(low|medium|high|urgent)$")
    assignee: str = Field(min_length=1, max_length=120)
    due_at: datetime
    project_id: str | None = None
    customer_id: str | None = None
    channel_id: str | None = None
    source_message_id: str | None = None
    labels: list[str] = Field(default_factory=list)
    estimate_hours: float | None = Field(default=None, ge=0, le=1000)


class TaskUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=240)
    description: str | None = Field(default=None, max_length=4000)
    status: str | None = Field(default=None, pattern="^(todo|in_progress|blocked|done)$")
    priority: str | None = Field(default=None, pattern="^(low|medium|high|urgent)$")
    assignee: str | None = Field(default=None, min_length=1, max_length=120)
    due_at: datetime | None = None
    project_id: str | None = None
    customer_id: str | None = None
    labels: list[str] | None = None
    position: int | None = None


class Defect(BaseModel):
    id: str
    title: str
    description: str = ""
    severity: str = "medium"
    status: str = "open"
    reporter_id: str
    reporter_name: str
    assignee_name: str | None = None
    repro_steps: str | None = None
    expected_behavior: str | None = None
    actual_behavior: str | None = None
    environment: str | None = None
    linked_channel_id: str | None = None
    linked_task_id: str | None = None
    project_id: str | None = None
    customer_id: str | None = None
    source_message_id: str | None = None
    target_date: datetime | None = None
    created_at: datetime
    updated_at: datetime


class DefectCreate(BaseModel):
    title: str = Field(min_length=1, max_length=240)
    description: str = Field(default="", max_length=4000)
    severity: str = Field(default="medium", pattern="^(low|medium|high|critical)$")
    assignee_name: str | None = Field(default=None, max_length=120)
    repro_steps: str | None = Field(default=None, max_length=4000)
    expected_behavior: str | None = Field(default=None, max_length=2000)
    actual_behavior: str | None = Field(default=None, max_length=2000)
    environment: str | None = Field(default=None, max_length=160)
    linked_channel_id: str | None = None
    project_id: str | None = None
    customer_id: str | None = None
    source_message_id: str | None = None
    target_date: datetime | None = None


class DefectUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=240)
    description: str | None = Field(default=None, max_length=4000)
    severity: str | None = Field(default=None, pattern="^(low|medium|high|critical)$")
    status: str | None = Field(
        default=None,
        pattern="^(open|assigned|in_progress|fixed|retest|verified|closed|reopened)$",
    )
    assignee_name: str | None = Field(default=None, max_length=120)
    repro_steps: str | None = Field(default=None, max_length=4000)
    environment: str | None = Field(default=None, max_length=160)


class OverviewResponse(BaseModel):
    tenant: TenantContext
    metrics: dict[str, int]
    focus: list[str]


T = TypeVar("T")


class CollectionResponse(BaseModel, Generic[T]):
    items: list[T]
    count: int
    tenant: TenantContext


class Workspace(BaseModel):
    id: str
    name: str
    slug: str
    business_model: str = "corporate_office"
    status: str = "active"


class Channel(BaseModel):
    id: str
    name: str
    channel_type: str = "public"
    description: str | None = None


class ChannelCreate(BaseModel):
    name: str = Field(min_length=1, max_length=80, pattern="^[a-zA-Z0-9_-]+$")
    channel_type: str = Field(default="public", pattern="^(public|private|dm)$")
    description: str | None = Field(default=None, max_length=280)


class Message(BaseModel):
    id: str
    channel_id: str
    sender_id: str
    sender_name: str
    body: str
    parent_message_id: str | None = None
    edited_at: datetime | None = None
    is_deleted: bool = False
    is_pinned: bool = False
    created_at: datetime


class MessageCreate(BaseModel):
    body: str = Field(min_length=1, max_length=4000)
    parent_message_id: str | None = None


class CalendarEvent(BaseModel):
    id: str
    title: str
    description: str = ""
    starts_at: datetime
    ends_at: datetime
    location: str | None = None
    meeting_url: str | None = None
    provider: str = "internal"
    project_id: str | None = None
    customer_id: str | None = None


class CalendarEventCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=2000)
    starts_at: datetime
    ends_at: datetime
    location: str | None = Field(default=None, max_length=160)
    meeting_url: str | None = Field(default=None, max_length=500)
    provider: str = Field(default="internal", max_length=60)
    project_id: str | None = None
    customer_id: str | None = None
    source_message_id: str | None = None


class Integration(BaseModel):
    provider: str
    status: str
    account_label: str | None = None
    scopes: list[str] = Field(default_factory=list)


class TeamMember(BaseModel):
    id: str | None = None
    user_id: str
    display_name: str
    email: str
    role: str
    department: str | None = None
    status: str = "active"


class TeamMemberInviteRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    full_name: str = Field(min_length=1, max_length=120)
    role: str = Field(
        default="developer",
        pattern="^(company_admin|manager|developer|tester|member)$",
    )
    department: str | None = Field(default=None, max_length=100)
    temporary_password: str | None = Field(default=None, min_length=8, max_length=128)
    redirect_to: str | None = Field(default=None, max_length=300)


class TeamMemberUpdateRequest(BaseModel):
    full_name: str | None = Field(default=None, min_length=1, max_length=120)
    role: str | None = Field(
        default=None,
        pattern="^(company_admin|manager|developer|tester|member)$",
    )
    department: str | None = Field(default=None, max_length=100)
    status: str | None = Field(default=None, pattern="^(active|invited|disabled)$")


class ForgotPasswordRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    redirect_to: str | None = Field(default=None, max_length=300)


class ResetPasswordRequest(BaseModel):
    access_token: str = Field(min_length=10)
    new_password: str = Field(min_length=8, max_length=128)


class MessageResponse(BaseModel):
    message: str


class CompanyResponse(BaseModel):
    id: str
    name: str
    slug: str
    business_model: str = "corporate_office"
    status: str = "active"
    max_members: int = 25
    member_count: int = 0
    created_at: datetime | None = None
    updated_at: datetime | None = None


class CompanyCreate(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    slug: str | None = Field(default=None, max_length=120)
    business_model: str = Field(
        default="corporate_office",
        pattern="^(corporate_office|workshop_training|agency_services|retail_inventory|manufacturing|custom)$",
    )
    status: str = Field(default="active", pattern="^(active|suspended|trial)$")
    max_members: int = Field(default=25, ge=1, le=5000)
    owner_email: str | None = Field(default=None, max_length=254)
    owner_name: str | None = Field(default=None, max_length=120)


class CompanyUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=160)
    business_model: str | None = Field(
        default=None,
        pattern="^(corporate_office|workshop_training|agency_services|retail_inventory|manufacturing|custom)$",
    )
    status: str | None = Field(default=None, pattern="^(active|suspended|trial)$")
    max_members: int | None = Field(default=None, ge=1, le=5000)


class ModuleCatalogItem(BaseModel):
    key: str
    default_title: str
    description: str
    category: str
    route_web: str
    route_mobile: str
    default_models_json: list[str] = Field(default_factory=list)
    sort_order: int = 100


class TenantCardUpdate(BaseModel):
    module_key: str
    is_enabled: bool | None = None
    custom_title: str | None = Field(default=None, max_length=80)
    custom_description: str | None = Field(default=None, max_length=280)
    sort_order: int | None = Field(default=None, ge=0, le=9999)
    can_view: bool | None = None
    can_create: bool | None = None
    can_edit: bool | None = None
    can_delete: bool | None = None


class BulkCardsUpdateRequest(BaseModel):
    cards: list[TenantCardUpdate] = Field(min_length=1)


class ApplyPresetRequest(BaseModel):
    business_model: str = Field(
        pattern="^(corporate_office|workshop_training|agency_services|retail_inventory|manufacturing|custom)$"
    )


class AppReleaseCreate(BaseModel):
    version_name: str = Field(min_length=1, max_length=40)
    version_code: int = Field(ge=1)
    apk_url: str = Field(min_length=1, max_length=500)
    sha256: str = Field(default="", max_length=128)
    file_size_mb: float = Field(default=0, ge=0, le=500)
    min_supported_version_code: int = Field(default=1, ge=1)
    release_notes: list[str] = Field(default_factory=list)


class AppReleaseRecord(BaseModel):
    id: str
    version_name: str
    version_code: int
    apk_url: str
    sha256: str = ""
    file_size_mb: float = 0
    release_notes: list[str] = Field(default_factory=list)
    is_latest: bool = False
    min_supported_version_code: int = 1
    published_by: str | None = None
    published_at: datetime | None = None


class PublicAppRelease(BaseModel):
    versionName: str
    versionCode: int
    apkUrl: str
    sha256: str
    fileSizeMb: float
    releaseDate: str
    releaseNotes: list[str]
    minSupportedVersionCode: int


class AuditLogEntry(BaseModel):
    id: str
    actor_user_id: str
    tenant_id: str | None = None
    action: str
    target_type: str
    target_id: str | None = None
    before_json: dict[str, Any] | list[Any] | None = None
    after_json: dict[str, Any] | list[Any] | None = None
    created_at: datetime
