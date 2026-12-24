from __future__ import annotations

from dataclasses import dataclass
from typing import Annotated, Callable

from fastapi import Depends, Header, HTTPException, Request

from app.core.config import Settings, get_settings
from app.core.presets import normalize_role, role_allows
from app.core.security import verify_supabase_jwt
from app.models.schemas import TenantContext
from app.services.supabase import SupabaseRepository


@dataclass(frozen=True)
class AuthPrincipal:
    user_id: str
    email: str
    display_name: str
    is_super_admin: bool
    tenant_id: str | None
    company_name: str | None
    company_status: str | None
    business_model: str
    role: str
    department: str | None
    access_token: str

    @property
    def tenant_context(self) -> TenantContext:
        if not self.tenant_id:
            raise HTTPException(status_code=403, detail="No active company membership found")
        return TenantContext(tenant_id=self.tenant_id, is_demo=False, source="supabase")


def _extract_bearer(authorization: str | None) -> str:
    if not authorization:
        raise HTTPException(status_code=401, detail="Authentication required")
    parts = authorization.strip().split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1].strip():
        raise HTTPException(status_code=401, detail="Invalid Authorization header")
    return parts[1].strip()


def get_current_user(
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
    authorization: Annotated[str | None, Header(alias="Authorization")] = None,
) -> AuthPrincipal:
    """
    Authenticate caller via Supabase JWT and resolve Super Admin flag +
    active company membership strictly from server-side tables.
    Never trusts client-supplied tenant_id headers/query params on regular routes.
    """
    token = _extract_bearer(authorization)
    claims = verify_supabase_jwt(token, settings)
    user_id = str(claims["sub"])
    email = str(claims.get("email") or "").lower()
    meta = claims.get("user_metadata") if isinstance(claims.get("user_metadata"), dict) else {}
    meta_name = str(meta.get("full_name") or meta.get("name") or email.split("@")[0] or "User")

    repo = SupabaseRepository(settings)
    is_super = repo.is_platform_admin(user_id)
    membership = repo.membership_for_auth_user(user_id, email)

    if membership:
        tenant_id = str(membership["tenant_id"])
        company = repo.company_by_id(tenant_id)
        if not company:
            raise HTTPException(status_code=403, detail="Workspace company was not found")
        role = normalize_role(str(membership.get("role") or "member"))
        principal = AuthPrincipal(
            user_id=user_id,
            email=str(membership.get("email") or email),
            display_name=str(membership.get("full_name") or membership.get("display_name") or meta_name),
            is_super_admin=is_super,
            tenant_id=tenant_id,
            company_name=str(company.get("name") or ""),
            company_status=str(company.get("status") or "active"),
            business_model=str(company.get("business_model") or "corporate_office"),
            role=role,
            department=membership.get("department"),
            access_token=token,
        )
    elif is_super:
        principal = AuthPrincipal(
            user_id=user_id,
            email=email,
            display_name=meta_name,
            is_super_admin=True,
            tenant_id=None,
            company_name=None,
            company_status="active",
            business_model="corporate_office",
            role="owner",
            department="Platform",
            access_token=token,
        )
    else:
        raise HTTPException(status_code=403, detail="Account has no active company workspace membership")

    request.state.auth_user_id = principal.user_id
    request.state.tenant_context_source = "supabase_jwt"
    return principal


CurrentUser = Annotated[AuthPrincipal, Depends(get_current_user)]


def require_super_admin(user: CurrentUser) -> AuthPrincipal:
    if not user.is_super_admin:
        raise HTTPException(status_code=403, detail="Platform Super Admin access required")
    return user


SuperAdminUser = Annotated[AuthPrincipal, Depends(require_super_admin)]


def require_card_access(module_key: str, action: str = "view") -> Callable[..., AuthPrincipal]:
    """
    Two-layer authorization dependency:
    - Layer 1 (Company Entitlement): company must be active/trial AND card enabled with requested flag.
    - Layer 2 (Corporate Role RBAC): caller's role inside the company must allow requested action.
    """
    def _dependency(
        user: CurrentUser,
        settings: Annotated[Settings, Depends(get_settings)],
    ) -> AuthPrincipal:
        if not user.tenant_id:
            raise HTTPException(status_code=403, detail="No active company selected")
        if user.company_status == "suspended":
            raise HTTPException(status_code=403, detail="This company workspace is suspended")

        repo = SupabaseRepository(settings)
        card = repo.tenant_card(user.tenant_id, module_key)
        if not card or not bool(card.get("is_enabled")):
            raise HTTPException(
                status_code=403,
                detail=f"Feature card '{module_key}' is disabled for your company",
            )

        flag_map = {
            "view": "can_view",
            "create": "can_create",
            "edit": "can_edit",
            "delete": "can_delete",
        }
        flag = flag_map.get(action, "can_view")
        if not bool(card.get(flag)):
            raise HTTPException(
                status_code=403,
                detail=f"Action '{action}' is disabled on '{module_key}' for your company",
            )

        if not role_allows(user.role, module_key, action):
            raise HTTPException(
                status_code=403,
                detail=f"Role '{user.role}' cannot perform '{action}' on '{module_key}'",
            )

        return user

    return _dependency


# Legacy alias kept only where a tenant context object is referenced internally
def get_tenant_context(user: CurrentUser) -> TenantContext:
    return user.tenant_context


TenantDependency = Annotated[TenantContext, Depends(get_tenant_context)]
