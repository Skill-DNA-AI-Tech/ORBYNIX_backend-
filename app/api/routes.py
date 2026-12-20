from fastapi import APIRouter, Depends

from app.core.auth import TenantDependency
from app.core.config import Settings, get_settings
from app.models.schemas import CollectionResponse, Customer, MeResponse, OverviewResponse, Task
from app.services.dashboard import get_member, get_overview, list_customers, list_tasks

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
