from fastapi import APIRouter, Depends

from app.core.auth import TenantDependency
from app.core.config import Settings, get_settings
from app.models.schemas import CalendarEvent, Channel, CollectionResponse, Customer, Integration, MeResponse, Message, MessageCreate, OverviewResponse, Task, Workspace
from app.services.dashboard import get_member, get_overview, list_customers, list_tasks
from app.services.supabase import SupabaseRepository

router = APIRouter(prefix="/api/v1")
SettingsDependency = Depends(get_settings)


@router.get("/overview", response_model=OverviewResponse)
def overview(tenant: TenantDependency, settings: Settings = SettingsDependency) -> OverviewResponse:
    return get_overview(tenant, settings)


@router.get("/customers", response_model=CollectionResponse[Customer])
def customers(tenant: TenantDependency, settings: Settings = SettingsDependency) -> CollectionResponse[Customer]:
    items = list_customers(tenant, settings)
    return CollectionResponse(items=items, count=len(items), tenant=tenant)


@router.get("/tasks", response_model=CollectionResponse[Task])
def tasks(tenant: TenantDependency, settings: Settings = SettingsDependency) -> CollectionResponse[Task]:
    items = list_tasks(tenant, settings)
    return CollectionResponse(items=items, count=len(items), tenant=tenant)


@router.get("/me", response_model=MeResponse)
def me(tenant: TenantDependency, settings: Settings = SettingsDependency) -> MeResponse:
    return get_member(settings)


@router.get("/workspace", response_model=Workspace)
def workspace(tenant: TenantDependency, settings: Settings = SettingsDependency) -> Workspace:
    return SupabaseRepository(settings).workspace()


@router.get("/channels", response_model=CollectionResponse[Channel])
def channels(tenant: TenantDependency, settings: Settings = SettingsDependency) -> CollectionResponse[Channel]:
    items = SupabaseRepository(settings).channels()
    return CollectionResponse(items=items, count=len(items), tenant=tenant)


@router.get("/channels/{channel_id}/messages", response_model=CollectionResponse[Message])
def channel_messages(channel_id: str, tenant: TenantDependency, settings: Settings = SettingsDependency) -> CollectionResponse[Message]:
    items = SupabaseRepository(settings).messages(channel_id)
    return CollectionResponse(items=items, count=len(items), tenant=tenant)


@router.post("/channels/{channel_id}/messages", response_model=Message, status_code=201)
def create_channel_message(channel_id: str, payload: MessageCreate, tenant: TenantDependency, settings: Settings = SettingsDependency) -> Message:
    member = get_member(settings)
    return SupabaseRepository(settings).create_message(channel_id, member.user_id, member.display_name, payload.body)


@router.get("/calendar/events", response_model=CollectionResponse[CalendarEvent])
def calendar_events(tenant: TenantDependency, settings: Settings = SettingsDependency) -> CollectionResponse[CalendarEvent]:
    items = SupabaseRepository(settings).calendar_events()
    return CollectionResponse(items=items, count=len(items), tenant=tenant)


@router.get("/integrations", response_model=CollectionResponse[Integration])
def integrations(tenant: TenantDependency, settings: Settings = SettingsDependency) -> CollectionResponse[Integration]:
    items = SupabaseRepository(settings).integrations()
    return CollectionResponse(items=items, count=len(items), tenant=tenant)
