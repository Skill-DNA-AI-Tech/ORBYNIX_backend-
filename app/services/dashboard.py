from app.data.demo import DEMO_CUSTOMERS, DEMO_TASKS
from app.models.schemas import Customer, OverviewResponse, Task, TenantContext


def list_customers(tenant: TenantContext) -> list[Customer]:
    _require_demo(tenant)
    return list(DEMO_CUSTOMERS)


def list_tasks(tenant: TenantContext) -> list[Task]:
    _require_demo(tenant)
    return list(DEMO_TASKS)


def get_overview(tenant: TenantContext) -> OverviewResponse:
    customers = list_customers(tenant)
    tasks = list_tasks(tenant)
    return OverviewResponse(
        tenant=tenant,
        metrics={
            "customers": len(customers),
            "active_customers": sum(customer.status == "active" for customer in customers),
            "open_tasks": sum(task.status != "done" for task in tasks),
            "at_risk_customers": sum(customer.status == "at_risk" for customer in customers),
        },
        focus=["Protect the Acme Health renewal", "Complete the Northstar Labs QBR follow-up"],
    )


def _require_demo(tenant: TenantContext) -> None:
    if not tenant.is_demo:
        raise ValueError("Only the explicitly configured demo context is available")
