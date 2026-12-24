from app.core.config import Settings
from app.models.schemas import Customer, MeResponse, OverviewResponse, Task, TenantContext
from app.services.supabase import SupabaseRepository


def list_customers(tenant: TenantContext, settings: Settings) -> list[Customer]:
    return SupabaseRepository(settings, tenant_id=tenant.tenant_id).customers()


def list_tasks(tenant: TenantContext, settings: Settings) -> list[Task]:
    return SupabaseRepository(settings, tenant_id=tenant.tenant_id).tasks()


def get_overview(tenant: TenantContext, settings: Settings) -> OverviewResponse:
    repo = SupabaseRepository(settings, tenant_id=tenant.tenant_id)
    customers = repo.customers()
    tasks = repo.tasks()
    return OverviewResponse(
        tenant=tenant,
        metrics={
            "customers": len(customers),
            "active_customers": sum(customer.status == "active" for customer in customers),
            "open_tasks": sum(task.status != "done" for task in tasks),
            "at_risk_customers": sum(customer.status == "at_risk" for customer in customers),
        },
        focus=[task.title for task in tasks if task.status != "done"][:3],
    )


def get_member(settings: Settings, tenant_id: str | None = None) -> MeResponse:
    return SupabaseRepository(settings, tenant_id=tenant_id).member()
