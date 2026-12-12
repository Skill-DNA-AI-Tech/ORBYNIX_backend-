from fastapi import APIRouter

from app.core.auth import TenantDependency
from app.models.schemas import CollectionResponse, Customer, MeResponse, OverviewResponse, Task
from app.services.dashboard import get_overview, list_customers, list_tasks

router = APIRouter(prefix="/api/v1")


@router.get("/overview", response_model=OverviewResponse)
def overview(tenant: TenantDependency) -> OverviewResponse:
    return get_overview(tenant)


@router.get("/customers", response_model=CollectionResponse[Customer])
def customers(tenant: TenantDependency) -> CollectionResponse[Customer]:
    items = list_customers(tenant)
    return CollectionResponse(items=items, count=len(items), tenant=tenant)


@router.get("/tasks", response_model=CollectionResponse[Task])
def tasks(tenant: TenantDependency) -> CollectionResponse[Task]:
    items = list_tasks(tenant)
    return CollectionResponse(items=items, count=len(items), tenant=tenant)


@router.get("/me", response_model=MeResponse)
def me(tenant: TenantDependency) -> MeResponse:
    return MeResponse(user_id="demo-user", display_name="Demo Operator", role="owner", tenant=tenant)

