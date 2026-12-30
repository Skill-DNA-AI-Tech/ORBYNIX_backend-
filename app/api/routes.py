from fastapi import APIRouter, Depends, Header, HTTPException, Response

from app.core.auth import AuthPrincipal, CurrentUser, SuperAdminUser, _extract_bearer, require_card_access
from app.core.config import Settings, get_settings
from app.core.presets import can_transition_defect
from app.core.security import (
    supabase_auth_forgot_password,
    supabase_auth_invite_user,
    supabase_auth_login,
    supabase_auth_logout,
    supabase_auth_refresh,
    supabase_auth_signup,
    supabase_auth_update_password,
    verify_supabase_jwt,
)
from app.models.schemas import (
    ApplyPresetRequest,
    AppReleaseCreate,
    AppReleaseRecord,
    AuditLogEntry,
    AuthLoginRequest,
    AuthRefreshRequest,
    AuthSessionResponse,
    AuthSignupRequest,
    BootstrapWorkspaceRequest,
    BulkCardsUpdateRequest,
    CalendarEvent,
    CalendarEventCreate,
    Channel,
    ChannelCreate,
    CollectionResponse,
    CompanyCreate,
    CompanyResponse,
    CompanyUpdate,
    Customer,
    CustomerCreate,
    CustomerUpdate,
    Defect,
    DefectCreate,
    DefectUpdate,
    ForgotPasswordRequest,
    Integration,
    MeResponse,
    Message,
    MessageCreate,
    MessageResponse,
    ModuleCatalogItem,
    OverviewResponse,
    PublicAppRelease,
    ResetPasswordRequest,
    ResolvedCard,
    Task,
    TaskCreate,
    TaskUpdate,
    TeamMember,
    TeamMemberInviteRequest,
    TeamMemberUpdateRequest,
    TenantContext,
    Workspace,
)
from app.services.dashboard import get_overview, list_customers, list_tasks
from app.services.supabase import SupabaseRepository

router = APIRouter(prefix="/api/v1")
SettingsDependency = Depends(get_settings)


# ------------------------------------------------------------------ Public APK Release
@router.get("/app-release/latest", response_model=PublicAppRelease)
def latest_app_release(settings: Settings = SettingsDependency) -> PublicAppRelease:
    release = SupabaseRepository(settings).latest_app_release()
    if not release:
        raise HTTPException(status_code=404, detail="No APK release has been published yet")
    return release


# ------------------------------------------------------------------ Auth Endpoints
@router.post("/auth/signup", response_model=AuthSessionResponse, status_code=201)
def auth_signup(payload: AuthSignupRequest, settings: Settings = SettingsDependency) -> AuthSessionResponse:
    """
    Create a normal Supabase Auth user and register a new trial company with caller as `owner`.
    Users can NEVER self-assign Super Admin during signup.
    """
    repo = SupabaseRepository(settings)
    # Fail fast before creating an orphan Supabase Auth user if SQL migrations are missing.
    repo._get("module_catalog", "key", limit=1, tenant_filter=False)

    created_user = supabase_auth_signup(settings, payload.email, payload.password, payload.full_name)
    auth_user_id = str(created_user.get("id") or "")
    if not auth_user_id:
        raise HTTPException(status_code=502, detail="Auth provider did not return user id")

    repo.create_company_with_owner(
        CompanyCreate(
            name=payload.company_name,
            business_model=payload.business_model,
            status="trial",
            owner_email=payload.email,
            owner_name=payload.full_name,
        ),
        owner_auth_user_id=auth_user_id,
        actor_user_id=auth_user_id,
    )

    session = supabase_auth_login(settings, payload.email, payload.password)
    return AuthSessionResponse(
        access_token=str(session["access_token"]),
        refresh_token=str(session["refresh_token"]),
        expires_in=int(session.get("expires_in") or 3600),
        expires_at=session.get("expires_at"),
        user_id=auth_user_id,
        email=payload.email.strip().lower(),
        display_name=payload.full_name.strip(),
        is_super_admin=False,
    )


@router.post("/auth/login", response_model=AuthSessionResponse)
def auth_login(payload: AuthLoginRequest, settings: Settings = SettingsDependency) -> AuthSessionResponse:
    session = supabase_auth_login(settings, payload.email, payload.password)
    user_info = session.get("user") if isinstance(session.get("user"), dict) else {}
    user_id = str(user_info.get("id") or "")
    email = str(user_info.get("email") or payload.email).lower()
    meta = user_info.get("user_metadata") if isinstance(user_info.get("user_metadata"), dict) else {}
    display_name = str(meta.get("full_name") or email.split("@")[0] or "User")
    is_super = SupabaseRepository(settings).is_platform_admin(user_id) if user_id else False
    return AuthSessionResponse(
        access_token=str(session["access_token"]),
        refresh_token=str(session["refresh_token"]),
        expires_in=int(session.get("expires_in") or 3600),
        expires_at=session.get("expires_at"),
        user_id=user_id,
        email=email,
        display_name=display_name,
        is_super_admin=is_super,
    )


@router.post("/auth/refresh", response_model=AuthSessionResponse)
def auth_refresh(payload: AuthRefreshRequest, settings: Settings = SettingsDependency) -> AuthSessionResponse:
    session = supabase_auth_refresh(settings, payload.refresh_token)
    user_info = session.get("user") if isinstance(session.get("user"), dict) else {}
    user_id = str(user_info.get("id") or "")
    email = str(user_info.get("email") or "").lower()
    meta = user_info.get("user_metadata") if isinstance(user_info.get("user_metadata"), dict) else {}
    display_name = str(meta.get("full_name") or email.split("@")[0] or "User")
    is_super = SupabaseRepository(settings).is_platform_admin(user_id) if user_id else False
    return AuthSessionResponse(
        access_token=str(session["access_token"]),
        refresh_token=str(session["refresh_token"]),
        expires_in=int(session.get("expires_in") or 3600),
        expires_at=session.get("expires_at"),
        user_id=user_id,
        email=email,
        display_name=display_name,
        is_super_admin=is_super,
    )


@router.post("/auth/logout", status_code=204)
def auth_logout(user: CurrentUser, settings: Settings = SettingsDependency) -> Response:
    supabase_auth_logout(settings, user.access_token)
    return Response(status_code=204)


@router.post("/auth/forgot-password", response_model=MessageResponse)
def auth_forgot_password(
    payload: ForgotPasswordRequest,
    settings: Settings = SettingsDependency,
) -> MessageResponse:
    """Public password reset trigger. Always returns a generic message to prevent email enumeration."""
    supabase_auth_forgot_password(settings, payload.email, payload.redirect_to)
    return MessageResponse(message="If an account exists for that email, a password reset link has been sent.")


@router.post("/auth/reset-password", response_model=MessageResponse)
def auth_reset_password(
    payload: ResetPasswordRequest,
    settings: Settings = SettingsDependency,
) -> MessageResponse:
    """Complete password reset using Supabase recovery access token."""
    supabase_auth_update_password(settings, payload.access_token, payload.new_password)
    return MessageResponse(message="Password updated successfully. You can now sign in.")


@router.post("/auth/bootstrap-workspace", response_model=MeResponse, status_code=201)
def auth_bootstrap_workspace(
    payload: BootstrapWorkspaceRequest,
    authorization: str | None = Header(default=None, alias="Authorization"),
    settings: Settings = SettingsDependency,
) -> MeResponse:
    """
    Allow a validly authenticated Supabase user who has NO company membership yet
    (e.g., created in Auth UI or before migrations ran) to safely create their own
    new trial company as `owner`. Strictly NEVER grants Super Admin and NEVER joins
    another company.
    """
    token = _extract_bearer(authorization)
    claims = verify_supabase_jwt(token, settings)
    user_id = str(claims["sub"])
    email = str(claims.get("email") or "").lower()
    meta = claims.get("user_metadata") if isinstance(claims.get("user_metadata"), dict) else {}
    display_name = (
        (payload.full_name or "").strip()
        or str(meta.get("full_name") or meta.get("name") or email.split("@")[0] or "Owner")
    )

    repo = SupabaseRepository(settings)
    if repo.membership_for_auth_user(user_id, email):
        raise HTTPException(status_code=409, detail="Account already belongs to a workspace")

    company = repo.create_company_with_owner(
        CompanyCreate(
            name=payload.company_name.strip(),
            business_model=payload.business_model,
            status="trial",
            owner_email=email or None,
            owner_name=display_name,
        ),
        owner_auth_user_id=user_id,
        actor_user_id=user_id,
    )
    is_super = repo.is_platform_admin(user_id)
    cards = repo.resolved_allowed_cards(company.id, "owner")
    return MeResponse(
        user_id=user_id,
        email=email,
        display_name=display_name,
        role="owner",
        department=None,
        is_super_admin=is_super,
        company_name=company.name,
        company_status=company.status,
        business_model=company.business_model,
        tenant=TenantContext(tenant_id=company.id, is_demo=False, source="supabase"),
        allowed_cards=cards,
    )


@router.get("/me", response_model=MeResponse)
def me(user: CurrentUser, settings: Settings = SettingsDependency) -> MeResponse:
    cards: list[ResolvedCard] = []
    tenant_ctx: TenantContext | None = None
    if user.tenant_id:
        tenant_ctx = TenantContext(tenant_id=user.tenant_id, is_demo=False, source="supabase")
        cards = SupabaseRepository(settings).resolved_allowed_cards(user.tenant_id, user.role)
    return MeResponse(
        user_id=user.user_id,
        email=user.email,
        display_name=user.display_name,
        role=user.role,
        department=user.department,
        is_super_admin=user.is_super_admin,
        company_name=user.company_name,
        company_status=user.company_status,
        business_model=user.business_model,
        tenant=tenant_ctx,
        allowed_cards=cards,
    )


# ------------------------------------------------------------------ Overview / Workspace
@router.get("/overview", response_model=OverviewResponse)
def overview(
    user: AuthPrincipal = Depends(require_card_access("overview", "view")),
    settings: Settings = SettingsDependency,
) -> OverviewResponse:
    return get_overview(user.tenant_context, settings)


@router.get("/workspace", response_model=Workspace)
def workspace(
    user: AuthPrincipal = Depends(require_card_access("connect_chat", "view")),
    settings: Settings = SettingsDependency,
) -> Workspace:
    return SupabaseRepository(settings, tenant_id=user.tenant_id).workspace()


@router.get("/members", response_model=CollectionResponse[TeamMember])
def members(
    user: AuthPrincipal = Depends(require_card_access("team_members", "view")),
    settings: Settings = SettingsDependency,
) -> CollectionResponse[TeamMember]:
    items = SupabaseRepository(settings, tenant_id=user.tenant_id).members()
    return CollectionResponse(items=items, count=len(items), tenant=user.tenant_context)


@router.post("/members", response_model=TeamMember, status_code=201)
def invite_member(
    payload: TeamMemberInviteRequest,
    user: AuthPrincipal = Depends(require_card_access("team_members", "create")),
    settings: Settings = SettingsDependency,
) -> TeamMember:
    """
    Invite or provision a corporate team member.
    - If temporary_password is supplied: creates active Supabase Auth user immediately.
    - Otherwise: sends Supabase invite email and marks member as 'invited'.
    Strictly forbids self-assigning 'owner' or Super Admin.
    """
    if payload.temporary_password:
        created_user = supabase_auth_signup(
            settings,
            payload.email,
            payload.temporary_password,
            payload.full_name,
        )
        auth_user_id = str(created_user.get("id") or "") or None
        status = "active"
    else:
        invited_user = supabase_auth_invite_user(
            settings,
            payload.email,
            payload.full_name,
            redirect_to=payload.redirect_to,
        )
        auth_user_id = str(invited_user.get("id") or "") or None
        status = "invited"

    return SupabaseRepository(settings, tenant_id=user.tenant_id).create_team_member(
        email=payload.email,
        full_name=payload.full_name,
        role=payload.role,
        department=payload.department,
        auth_user_id=auth_user_id,
        status=status,
        actor_user_id=user.user_id,
    )


@router.patch("/members/{member_id}", response_model=TeamMember)
def update_member(
    member_id: str,
    payload: TeamMemberUpdateRequest,
    user: AuthPrincipal = Depends(require_card_access("team_members", "edit")),
    settings: Settings = SettingsDependency,
) -> TeamMember:
    updates = payload.model_dump(exclude_unset=True, exclude_none=True)
    return SupabaseRepository(settings, tenant_id=user.tenant_id).update_team_member(
        member_id,
        updates,
        actor_user_id=user.user_id,
    )


@router.delete("/members/{member_id}", status_code=204)
def delete_member(
    member_id: str,
    user: AuthPrincipal = Depends(require_card_access("team_members", "delete")),
    settings: Settings = SettingsDependency,
) -> Response:
    SupabaseRepository(settings, tenant_id=user.tenant_id).delete_team_member(
        member_id,
        actor_user_id=user.user_id,
    )
    return Response(status_code=204)


# ------------------------------------------------------------------ Customers & CRM
@router.get("/customers", response_model=CollectionResponse[Customer])
def customers(
    user: AuthPrincipal = Depends(require_card_access("customers_crm", "view")),
    settings: Settings = SettingsDependency,
) -> CollectionResponse[Customer]:
    items = list_customers(user.tenant_context, settings)
    return CollectionResponse(items=items, count=len(items), tenant=user.tenant_context)


@router.post("/customers", response_model=Customer, status_code=201)
def create_customer(
    payload: CustomerCreate,
    user: AuthPrincipal = Depends(require_card_access("customers_crm", "create")),
    settings: Settings = SettingsDependency,
) -> Customer:
    return SupabaseRepository(settings, tenant_id=user.tenant_id).create_customer(payload)


@router.patch("/customers/{customer_id}", response_model=Customer)
def update_customer(
    customer_id: str,
    payload: CustomerUpdate,
    user: AuthPrincipal = Depends(require_card_access("customers_crm", "edit")),
    settings: Settings = SettingsDependency,
) -> Customer:
    return SupabaseRepository(settings, tenant_id=user.tenant_id).update_customer(customer_id, payload)


@router.delete("/customers/{customer_id}", status_code=204)
def delete_customer(
    customer_id: str,
    user: AuthPrincipal = Depends(require_card_access("customers_crm", "delete")),
    settings: Settings = SettingsDependency,
) -> Response:
    SupabaseRepository(settings, tenant_id=user.tenant_id).delete_customer(customer_id)
    return Response(status_code=204)


# ------------------------------------------------------------------ Projects & Tasks
@router.get("/tasks", response_model=CollectionResponse[Task])
def tasks(
    user: AuthPrincipal = Depends(require_card_access("projects_tasks", "view")),
    settings: Settings = SettingsDependency,
) -> CollectionResponse[Task]:
    items = list_tasks(user.tenant_context, settings)
    return CollectionResponse(items=items, count=len(items), tenant=user.tenant_context)


@router.post("/tasks", response_model=Task, status_code=201)
def create_task(
    payload: TaskCreate,
    user: AuthPrincipal = Depends(require_card_access("projects_tasks", "create")),
    settings: Settings = SettingsDependency,
) -> Task:
    return SupabaseRepository(settings, tenant_id=user.tenant_id).create_task(payload)


@router.patch("/tasks/{task_id}", response_model=Task)
def update_task(
    task_id: str,
    payload: TaskUpdate,
    user: AuthPrincipal = Depends(require_card_access("projects_tasks", "edit")),
    settings: Settings = SettingsDependency,
) -> Task:
    return SupabaseRepository(settings, tenant_id=user.tenant_id).update_task(task_id, payload)


@router.delete("/tasks/{task_id}", status_code=204)
def delete_task(
    task_id: str,
    user: AuthPrincipal = Depends(require_card_access("projects_tasks", "delete")),
    settings: Settings = SettingsDependency,
) -> Response:
    SupabaseRepository(settings, tenant_id=user.tenant_id).delete_task(task_id)
    return Response(status_code=204)


# ------------------------------------------------------------------ Corporate Defects & QA
@router.get("/defects", response_model=CollectionResponse[Defect])
def list_defects(
    user: AuthPrincipal = Depends(require_card_access("defects_qa", "view")),
    settings: Settings = SettingsDependency,
) -> CollectionResponse[Defect]:
    items = SupabaseRepository(settings, tenant_id=user.tenant_id).defects()
    return CollectionResponse(items=items, count=len(items), tenant=user.tenant_context)


@router.post("/defects", response_model=Defect, status_code=201)
def create_defect(
    payload: DefectCreate,
    user: AuthPrincipal = Depends(require_card_access("defects_qa", "create")),
    settings: Settings = SettingsDependency,
) -> Defect:
    return SupabaseRepository(settings, tenant_id=user.tenant_id).create_defect(
        payload,
        reporter_id=user.user_id,
        reporter_name=user.display_name,
    )


@router.patch("/defects/{defect_id}", response_model=Defect)
def update_defect(
    defect_id: str,
    payload: DefectUpdate,
    user: AuthPrincipal = Depends(require_card_access("defects_qa", "edit")),
    settings: Settings = SettingsDependency,
) -> Defect:
    repo = SupabaseRepository(settings, tenant_id=user.tenant_id)
    existing = repo.defect_by_id(defect_id)
    if not existing:
        raise HTTPException(status_code=404, detail="Defect was not found")
    if payload.status and payload.status != existing.status:
        allowed, reason = can_transition_defect(user.role, existing.status, payload.status)
        if not allowed:
            raise HTTPException(status_code=403, detail=reason)
    return repo.update_defect(defect_id, payload)


@router.delete("/defects/{defect_id}", status_code=204)
def delete_defect(
    defect_id: str,
    user: AuthPrincipal = Depends(require_card_access("defects_qa", "delete")),
    settings: Settings = SettingsDependency,
) -> Response:
    SupabaseRepository(settings, tenant_id=user.tenant_id).delete_defect(defect_id)
    return Response(status_code=204)


# ------------------------------------------------------------------ Connect Chat & Channels
@router.get("/channels", response_model=CollectionResponse[Channel])
def channels(
    user: AuthPrincipal = Depends(require_card_access("connect_chat", "view")),
    settings: Settings = SettingsDependency,
) -> CollectionResponse[Channel]:
    items = SupabaseRepository(settings, tenant_id=user.tenant_id).channels()
    return CollectionResponse(items=items, count=len(items), tenant=user.tenant_context)


@router.post("/channels", response_model=Channel, status_code=201)
def create_channel(
    payload: ChannelCreate,
    user: AuthPrincipal = Depends(require_card_access("connect_chat", "create")),
    settings: Settings = SettingsDependency,
) -> Channel:
    return SupabaseRepository(settings, tenant_id=user.tenant_id).create_channel(payload)


@router.get("/channels/{channel_id}/messages", response_model=CollectionResponse[Message])
def channel_messages(
    channel_id: str,
    user: AuthPrincipal = Depends(require_card_access("connect_chat", "view")),
    settings: Settings = SettingsDependency,
) -> CollectionResponse[Message]:
    items = SupabaseRepository(settings, tenant_id=user.tenant_id).messages(channel_id)
    return CollectionResponse(items=items, count=len(items), tenant=user.tenant_context)


@router.post("/channels/{channel_id}/messages", response_model=Message, status_code=201)
def create_channel_message(
    channel_id: str,
    payload: MessageCreate,
    user: AuthPrincipal = Depends(require_card_access("connect_chat", "create")),
    settings: Settings = SettingsDependency,
) -> Message:
    return SupabaseRepository(settings, tenant_id=user.tenant_id).create_message(
        channel_id,
        user.user_id,
        user.display_name,
        payload.body,
        parent_message_id=payload.parent_message_id,
    )


# ------------------------------------------------------------------ Calendar & Integrations
@router.get("/calendar/events", response_model=CollectionResponse[CalendarEvent])
def calendar_events(
    user: AuthPrincipal = Depends(require_card_access("calendar", "view")),
    settings: Settings = SettingsDependency,
) -> CollectionResponse[CalendarEvent]:
    items = SupabaseRepository(settings, tenant_id=user.tenant_id).calendar_events()
    return CollectionResponse(items=items, count=len(items), tenant=user.tenant_context)


@router.post("/calendar/events", response_model=CalendarEvent, status_code=201)
def create_calendar_event(
    payload: CalendarEventCreate,
    user: AuthPrincipal = Depends(require_card_access("calendar", "create")),
    settings: Settings = SettingsDependency,
) -> CalendarEvent:
    return SupabaseRepository(settings, tenant_id=user.tenant_id).create_calendar_event(payload)


@router.delete("/calendar/events/{event_id}", status_code=204)
def delete_calendar_event(
    event_id: str,
    user: AuthPrincipal = Depends(require_card_access("calendar", "delete")),
    settings: Settings = SettingsDependency,
) -> Response:
    SupabaseRepository(settings, tenant_id=user.tenant_id).delete_calendar_event(event_id)
    return Response(status_code=204)


@router.get("/integrations", response_model=CollectionResponse[Integration])
def integrations(
    user: AuthPrincipal = Depends(require_card_access("connect_chat", "view")),
    settings: Settings = SettingsDependency,
) -> CollectionResponse[Integration]:
    items = SupabaseRepository(settings, tenant_id=user.tenant_id).integrations()
    return CollectionResponse(items=items, count=len(items), tenant=user.tenant_context)


# ------------------------------------------------------------------ Super Admin Console
@router.get("/super-admin/module-catalog", response_model=list[ModuleCatalogItem])
def super_admin_module_catalog(
    _admin: SuperAdminUser,
    settings: Settings = SettingsDependency,
) -> list[ModuleCatalogItem]:
    return SupabaseRepository(settings).module_catalog()


@router.get("/super-admin/companies", response_model=list[CompanyResponse])
def super_admin_list_companies(
    _admin: SuperAdminUser,
    settings: Settings = SettingsDependency,
) -> list[CompanyResponse]:
    return SupabaseRepository(settings).list_companies()


@router.post("/super-admin/companies", response_model=CompanyResponse, status_code=201)
def super_admin_create_company(
    payload: CompanyCreate,
    admin: SuperAdminUser,
    settings: Settings = SettingsDependency,
) -> CompanyResponse:
    return SupabaseRepository(settings).create_company_with_owner(
        payload,
        actor_user_id=admin.user_id,
    )


@router.patch("/super-admin/companies/{company_id}", response_model=CompanyResponse)
def super_admin_update_company(
    company_id: str,
    payload: CompanyUpdate,
    admin: SuperAdminUser,
    settings: Settings = SettingsDependency,
) -> CompanyResponse:
    return SupabaseRepository(settings).update_company(company_id, payload, admin.user_id)


@router.get("/super-admin/companies/{company_id}/cards", response_model=list[ResolvedCard])
def super_admin_get_company_cards(
    company_id: str,
    _admin: SuperAdminUser,
    settings: Settings = SettingsDependency,
) -> list[ResolvedCard]:
    return SupabaseRepository(settings).resolved_allowed_cards(company_id, "owner")


@router.patch("/super-admin/companies/{company_id}/cards", response_model=list[ResolvedCard])
def super_admin_update_company_cards(
    company_id: str,
    payload: BulkCardsUpdateRequest,
    admin: SuperAdminUser,
    settings: Settings = SettingsDependency,
) -> list[ResolvedCard]:
    return SupabaseRepository(settings).update_tenant_cards(company_id, payload.cards, admin.user_id)


@router.post("/super-admin/companies/{company_id}/apply-preset", response_model=list[ResolvedCard])
def super_admin_apply_preset(
    company_id: str,
    payload: ApplyPresetRequest,
    admin: SuperAdminUser,
    settings: Settings = SettingsDependency,
) -> list[ResolvedCard]:
    repo = SupabaseRepository(settings)
    repo.update_company(company_id, CompanyUpdate(business_model=payload.business_model), admin.user_id)
    return repo.seed_tenant_cards_for_model(company_id, payload.business_model, actor_id=admin.user_id)


@router.get("/super-admin/audit-logs", response_model=list[AuditLogEntry])
def super_admin_audit_logs(
    _admin: SuperAdminUser,
    settings: Settings = SettingsDependency,
) -> list[AuditLogEntry]:
    return SupabaseRepository(settings).list_audit_logs()


@router.get("/super-admin/app-releases", response_model=list[AppReleaseRecord])
def super_admin_list_app_releases(
    _admin: SuperAdminUser,
    settings: Settings = SettingsDependency,
) -> list[AppReleaseRecord]:
    return SupabaseRepository(settings).list_app_releases()


@router.post("/super-admin/app-releases", response_model=AppReleaseRecord, status_code=201)
def super_admin_publish_app_release(
    payload: AppReleaseCreate,
    admin: SuperAdminUser,
    settings: Settings = SettingsDependency,
) -> AppReleaseRecord:
    return SupabaseRepository(settings).publish_app_release(payload, admin.user_id)
