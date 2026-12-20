from typing import Annotated

from fastapi import Depends, HTTPException, Request

from app.core.config import Settings, get_settings
from app.models.schemas import TenantContext


def get_tenant_context(
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
) -> TenantContext:
    """Return the server-configured tenant; request tenant headers are never trusted."""
    if not settings.tenant_id:
        raise HTTPException(status_code=503, detail="Production tenant is not configured")
    request.state.tenant_context_source = "supabase"
    return TenantContext(tenant_id=settings.tenant_id, is_demo=False, source="supabase")


TenantDependency = Annotated[TenantContext, Depends(get_tenant_context)]
