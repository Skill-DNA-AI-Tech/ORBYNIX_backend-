from typing import Annotated

from fastapi import Depends, Request

from app.core.config import Settings, get_settings
from app.models.schemas import TenantContext


def get_tenant_context(
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
) -> TenantContext:
    """Return server-controlled demo context; client tenant IDs are never trusted.

    Production replacement: validate the bearer token/session, resolve its subject,
    and obtain tenant membership from the identity provider/database. The request
    headers and query parameters are intentionally ignored here.
    """
    request.state.tenant_context_source = "demo"
    return TenantContext(tenant_id=settings.demo_tenant_id, is_demo=True, source="demo")


TenantDependency = Annotated[TenantContext, Depends(get_tenant_context)]
