from __future__ import annotations

import re
from typing import Any
from urllib.parse import quote

import httpx
from fastapi import HTTPException
from pydantic import SecretStr

from app.core.config import Settings
from app.core.presets import BUSINESS_MODEL_PRESETS, MODULE_CATALOG_SEED, role_allows
from app.models.schemas import (
    AppReleaseCreate,
    AppReleaseRecord,
    AuditLogEntry,
    CalendarEvent,
    CalendarEventCreate,
    Channel,
    ChannelCreate,
    CompanyCreate,
    CompanyResponse,
    CompanyUpdate,
    Customer,
    CustomerCreate,
    CustomerUpdate,
    Defect,
    DefectCreate,
    DefectUpdate,
    Integration,
    MeResponse,
    Message,
    ModuleCatalogItem,
    PublicAppRelease,
    ResolvedCard,
    Task,
    TaskCreate,
    TaskUpdate,
    TeamMember,
    TenantCardUpdate,
    TenantContext,
    Workspace,
)


def _slugify(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", value.strip().lower()).strip("-")
    return slug or "workspace"


class SupabaseRepository:
    def __init__(self, settings: Settings, tenant_id: str | None = None) -> None:
        if not settings.supabase_url or not settings.supabase_service_role_key:
            raise HTTPException(
                status_code=503,
                detail="Production database configuration is missing",
            )
        self.base_url = settings.supabase_url.rstrip("/") + "/rest/v1"
        self.service_role_key: SecretStr = settings.supabase_service_role_key
        self.tenant_id = tenant_id or settings.tenant_id or ""

    def _require_tenant(self) -> str:
        if not self.tenant_id:
            raise HTTPException(status_code=403, detail="No active company tenant selected")
        return self.tenant_id

    def _headers(self, extra: dict[str, str] | None = None) -> dict[str, str]:
        key = self.service_role_key.get_secret_value()
        headers = {"apikey": key, "Authorization": f"Bearer {key}"}
        if extra:
            headers.update(extra)
        return headers

    def _handle_http_error(self, exc: httpx.HTTPStatusError) -> HTTPException:
        status = exc.response.status_code
        body_text = ""
        try:
            err_json = exc.response.json()
            code = str(err_json.get("code") or "")
            msg = str(err_json.get("message") or "")
            if code in ("PGRST205", "42P01"):
                return HTTPException(
                    status_code=503,
                    detail=f"Database schema missing ({msg or 'table not found'}). Run supabase/SETUP_ALL_ORBYNIX.sql in Supabase SQL Editor.",
                )
            if code in ("PGRST204", "42703"):
                return HTTPException(
                    status_code=503,
                    detail=f"Database column missing ({msg}). Run supabase/SETUP_ALL_ORBYNIX.sql in Supabase SQL Editor.",
                )
            body_text = msg
        except Exception:
            pass
        if status == 409:
            return HTTPException(status_code=409, detail="A record with that unique value already exists")
        if status == 404:
            return HTTPException(status_code=404, detail=body_text or "Record was not found")
        if status == 400:
            return HTTPException(status_code=400, detail=body_text or "Invalid database request payload")
        return HTTPException(status_code=503, detail="Production database is unavailable")

    def _get(
        self,
        table: str,
        select: str,
        order: str | None = None,
        limit: int = 1000,
        tenant_filter: bool = True,
        filters: dict[str, str] | None = None,
    ) -> list[dict[str, Any]]:
        params: dict[str, str | int] = {"select": select, "limit": limit}
        if tenant_filter:
            params["tenant_id"] = f"eq.{quote(self._require_tenant(), safe='')}"
        if filters:
            for column, value in filters.items():
                params[column] = value
        if order:
            params["order"] = order
        try:
            response = httpx.get(
                f"{self.base_url}/{table}",
                headers=self._headers(),
                params=params,
                timeout=10.0,
            )
            response.raise_for_status()
            payload = response.json()
        except httpx.HTTPStatusError as exc:
            raise self._handle_http_error(exc) from exc
        except httpx.HTTPError as exc:
            raise HTTPException(status_code=503, detail="Production database is unavailable") from exc
        if not isinstance(payload, list):
            raise HTTPException(status_code=502, detail="Production database returned an invalid response")
        return payload

    def _post(
        self,
        table: str,
        body: dict[str, Any],
        prefer: str = "return=representation",
        on_conflict: str | None = None,
    ) -> dict[str, Any]:
        params = {"on_conflict": on_conflict} if on_conflict else None
        try:
            response = httpx.post(
                f"{self.base_url}/{table}",
                headers=self._headers({"Content-Type": "application/json", "Prefer": prefer}),
                params=params,
                json=body,
                timeout=10.0,
            )
            response.raise_for_status()
            payload = response.json()
        except httpx.HTTPStatusError as exc:
            raise self._handle_http_error(exc) from exc
        except httpx.HTTPError as exc:
            raise HTTPException(status_code=503, detail="Production database is unavailable") from exc
        if not isinstance(payload, list) or not payload:
            raise HTTPException(status_code=502, detail="Production database returned an invalid response")
        return payload[0]

    def _patch(
        self,
        table: str,
        params: dict[str, str],
        body: dict[str, Any],
    ) -> list[dict[str, Any]]:
        if not body:
            raise HTTPException(status_code=400, detail="No fields supplied to update")
        try:
            response = httpx.patch(
                f"{self.base_url}/{table}",
                headers=self._headers({"Content-Type": "application/json", "Prefer": "return=representation"}),
                params=params,
                json=body,
                timeout=10.0,
            )
            response.raise_for_status()
            payload = response.json()
        except httpx.HTTPStatusError as exc:
            raise self._handle_http_error(exc) from exc
        except httpx.HTTPError as exc:
            raise HTTPException(status_code=503, detail="Production database is unavailable") from exc
        return payload if isinstance(payload, list) else []

    def _patch_tenant_record(self, table: str, record_id: str, body: dict[str, Any]) -> dict[str, Any]:
        rows = self._patch(
            table,
            {
                "id": f"eq.{quote(record_id, safe='')}",
                "tenant_id": f"eq.{quote(self._require_tenant(), safe='')}",
            },
            body,
        )
        if not rows:
            raise HTTPException(status_code=404, detail="Record was not found")
        return rows[0]

    def _delete_tenant_record(self, table: str, record_id: str) -> None:
        params = {
            "id": f"eq.{quote(record_id, safe='')}",
            "tenant_id": f"eq.{quote(self._require_tenant(), safe='')}",
        }
        try:
            response = httpx.delete(
                f"{self.base_url}/{table}",
                headers=self._headers({"Prefer": "return=representation"}),
                params=params,
                timeout=10.0,
            )
            response.raise_for_status()
            payload = response.json()
        except httpx.HTTPStatusError as exc:
            raise self._handle_http_error(exc) from exc
        except httpx.HTTPError as exc:
            raise HTTPException(status_code=503, detail="Production database is unavailable") from exc
        if not isinstance(payload, list) or not payload:
            raise HTTPException(status_code=404, detail="Record was not found")

    # ------------------------------------------------------------------ Auth & RBAC
    def is_platform_admin(self, user_id: str) -> bool:
        try:
            rows = self._get(
                "platform_admins",
                "user_id,is_active",
                limit=1,
                tenant_filter=False,
                filters={
                    "user_id": f"eq.{quote(user_id, safe='')}",
                    "is_active": "eq.true",
                },
            )
            return bool(rows)
        except HTTPException:
            return False

    def membership_for_auth_user(self, user_id: str, email: str) -> dict[str, Any] | None:
        rows = self._get(
            "workspace_members",
            "id,tenant_id,user_id,auth_user_id,display_name,full_name,email,role,department,status",
            limit=1,
            tenant_filter=False,
            filters={
                "auth_user_id": f"eq.{quote(user_id, safe='')}",
                "status": "eq.active",
            },
        )
        if rows:
            return rows[0]
        if email:
            by_email = self._get(
                "workspace_members",
                "id,tenant_id,user_id,auth_user_id,display_name,full_name,email,role,department,status",
                limit=1,
                tenant_filter=False,
                filters={
                    "email": f"eq.{quote(email.lower(), safe='')}",
                    "status": "neq.disabled",
                },
            )
            if by_email:
                row = by_email[0]
                if not row.get("auth_user_id"):
                    self._patch(
                        "workspace_members",
                        {"id": f"eq.{quote(str(row['id']), safe='')}"},
                        {"auth_user_id": user_id, "status": "active"},
                    )
                return row
        return None

    def company_by_id(self, tenant_id: str) -> dict[str, Any] | None:
        rows = self._get(
            "tenants",
            "id,name,slug,business_model,status,max_members,created_at,updated_at",
            limit=1,
            tenant_filter=False,
            filters={"id": f"eq.{quote(tenant_id, safe='')}"},
        )
        return rows[0] if rows else None

    def module_catalog(self) -> list[ModuleCatalogItem]:
        rows = self._get(
            "module_catalog",
            "key,default_title,description,category,route_web,route_mobile,default_models_json,sort_order",
            order="sort_order.asc",
            tenant_filter=False,
        )
        return [ModuleCatalogItem.model_validate(row) for row in rows]

    def tenant_cards_raw(self, tenant_id: str) -> list[dict[str, Any]]:
        return self._get(
            "tenant_module_cards",
            "module_key,is_enabled,custom_title,custom_description,sort_order,can_view,can_create,can_edit,can_delete",
            order="sort_order.asc",
            tenant_filter=False,
            filters={"tenant_id": f"eq.{quote(tenant_id, safe='')}"},
        )

    def tenant_card(self, tenant_id: str, module_key: str) -> dict[str, Any] | None:
        rows = self._get(
            "tenant_module_cards",
            "module_key,is_enabled,custom_title,custom_description,sort_order,can_view,can_create,can_edit,can_delete",
            limit=1,
            tenant_filter=False,
            filters={
                "tenant_id": f"eq.{quote(tenant_id, safe='')}",
                "module_key": f"eq.{quote(module_key, safe='')}",
            },
        )
        return rows[0] if rows else None

    def resolved_allowed_cards(self, tenant_id: str, role: str) -> list[ResolvedCard]:
        catalog = self.module_catalog()
        overrides = {row["module_key"]: row for row in self.tenant_cards_raw(tenant_id)}
        resolved: list[ResolvedCard] = []
        for item in catalog:
            ov = overrides.get(item.key)
            if not ov:
                continue
            is_enabled = bool(ov.get("is_enabled"))
            can_view = is_enabled and bool(ov.get("can_view")) and role_allows(role, item.key, "view")
            can_create = is_enabled and bool(ov.get("can_create")) and role_allows(role, item.key, "create")
            can_edit = is_enabled and bool(ov.get("can_edit")) and role_allows(role, item.key, "edit")
            can_delete = is_enabled and bool(ov.get("can_delete")) and role_allows(role, item.key, "delete")
            resolved.append(
                ResolvedCard(
                    key=item.key,
                    title=(ov.get("custom_title") or item.default_title),
                    description=(ov.get("custom_description") or item.description),
                    category=item.category,
                    route_web=item.route_web,
                    route_mobile=item.route_mobile,
                    sort_order=int(ov.get("sort_order") if ov.get("sort_order") is not None else item.sort_order),
                    is_enabled=is_enabled,
                    can_view=can_view,
                    can_create=can_create,
                    can_edit=can_edit,
                    can_delete=can_delete,
                )
            )
        resolved.sort(key=lambda c: c.sort_order)
        return resolved

    def seed_tenant_cards_for_model(self, tenant_id: str, business_model: str, actor_id: str | None = None) -> list[ResolvedCard]:
        enabled_keys = BUSINESS_MODEL_PRESETS.get(business_model, BUSINESS_MODEL_PRESETS["corporate_office"])
        catalog_rows = self._get(
            "module_catalog",
            "key,default_title,description,sort_order",
            order="sort_order.asc",
            tenant_filter=False,
        ) or MODULE_CATALOG_SEED

        for item in catalog_rows:
            key = str(item["key"])
            enabled = key in enabled_keys
            body = {
                "tenant_id": tenant_id,
                "module_key": key,
                "is_enabled": enabled,
                "sort_order": int(item.get("sort_order", 100)),
                "can_view": True,
                "can_create": key not in ("reports",),
                "can_edit": key not in ("reports",),
                "can_delete": key in ("projects_tasks", "defects_qa", "calendar", "customers_crm", "team_members"),
                "updated_by": actor_id,
            }
            self._post(
                "tenant_module_cards",
                body,
                prefer="resolution=merge-duplicates,return=representation",
                on_conflict="tenant_id,module_key",
            )
        return self.resolved_allowed_cards(tenant_id, "owner")

    def create_company_with_owner(
        self,
        payload: CompanyCreate,
        owner_auth_user_id: str | None = None,
        actor_user_id: str | None = None,
    ) -> CompanyResponse:
        slug_base = _slugify(payload.slug or payload.name)
        existing = self._get(
            "tenants",
            "id",
            limit=1,
            tenant_filter=False,
            filters={"slug": f"eq.{quote(slug_base, safe='')}"},
        )
        slug = slug_base if not existing else f"{slug_base}-{str(hash(payload.name))[-4:]}"
        company_row = self._post(
            "tenants",
            {
                "name": payload.name.strip(),
                "slug": slug,
                "business_model": payload.business_model,
                "status": payload.status,
                "max_members": payload.max_members,
            },
        )
        tenant_id = str(company_row["id"])
        self.seed_tenant_cards_for_model(tenant_id, payload.business_model, actor_id=actor_user_id)
        try:
            self._post(
                "channels",
                {
                    "tenant_id": tenant_id,
                    "name": "general",
                    "channel_type": "public",
                    "description": "Company-wide announcements and team chat",
                },
            )
        except HTTPException:
            pass

        if payload.owner_email:
            email = payload.owner_email.strip().lower()
            name = (payload.owner_name or email.split("@")[0]).strip()
            self._post(
                "workspace_members",
                {
                    "tenant_id": tenant_id,
                    "user_id": owner_auth_user_id or f"owner-{slug}",
                    "auth_user_id": owner_auth_user_id,
                    "display_name": name,
                    "full_name": name,
                    "email": email,
                    "role": "owner",
                    "status": "active" if owner_auth_user_id else "invited",
                },
            )
        if actor_user_id:
            self.write_audit_log(
                actor_user_id=actor_user_id,
                tenant_id=tenant_id,
                action="company.created",
                target_type="company",
                target_id=tenant_id,
                after_json=company_row,
            )
        return CompanyResponse(
            id=tenant_id,
            name=str(company_row["name"]),
            slug=str(company_row["slug"]),
            business_model=str(company_row.get("business_model") or "corporate_office"),
            status=str(company_row.get("status") or "active"),
            max_members=int(company_row.get("max_members") or 25),
            member_count=1 if payload.owner_email else 0,
        )

    def list_companies(self) -> list[CompanyResponse]:
        tenants = self._get(
            "tenants",
            "id,name,slug,business_model,status,max_members,created_at,updated_at",
            order="created_at.desc",
            tenant_filter=False,
        )
        members = self._get("workspace_members", "tenant_id", tenant_filter=False)
        counts: dict[str, int] = {}
        for m in members:
            tid = str(m.get("tenant_id"))
            counts[tid] = counts.get(tid, 0) + 1
        return [
            CompanyResponse(
                id=str(row["id"]),
                name=str(row["name"]),
                slug=str(row["slug"]),
                business_model=str(row.get("business_model") or "corporate_office"),
                status=str(row.get("status") or "active"),
                max_members=int(row.get("max_members") or 25),
                member_count=counts.get(str(row["id"]), 0),
                created_at=row.get("created_at"),
                updated_at=row.get("updated_at"),
            )
            for row in tenants
        ]

    def update_company(self, company_id: str, payload: CompanyUpdate, actor_user_id: str) -> CompanyResponse:
        before = self.company_by_id(company_id)
        if not before:
            raise HTTPException(status_code=404, detail="Company was not found")
        updates = payload.model_dump(exclude_unset=True, exclude_none=True)
        rows = self._patch("tenants", {"id": f"eq.{quote(company_id, safe='')}"}, updates)
        after = rows[0] if rows else before
        self.write_audit_log(
            actor_user_id=actor_user_id,
            tenant_id=company_id,
            action="company.updated",
            target_type="company",
            target_id=company_id,
            before_json=before,
            after_json=after,
        )
        return CompanyResponse(
            id=str(after["id"]),
            name=str(after["name"]),
            slug=str(after["slug"]),
            business_model=str(after.get("business_model") or "corporate_office"),
            status=str(after.get("status") or "active"),
            max_members=int(after.get("max_members") or 25),
            updated_at=after.get("updated_at"),
        )

    def update_tenant_cards(
        self,
        company_id: str,
        cards: list[TenantCardUpdate],
        actor_user_id: str,
    ) -> list[ResolvedCard]:
        before = self.tenant_cards_raw(company_id)
        for card in cards:
            body = card.model_dump(exclude_unset=True)
            body["tenant_id"] = company_id
            body["updated_by"] = actor_user_id
            self._post(
                "tenant_module_cards",
                body,
                prefer="resolution=merge-duplicates,return=representation",
                on_conflict="tenant_id,module_key",
            )
        after = self.tenant_cards_raw(company_id)
        self.write_audit_log(
            actor_user_id=actor_user_id,
            tenant_id=company_id,
            action="company.cards_updated",
            target_type="tenant_module_cards",
            target_id=company_id,
            before_json=before,
            after_json=after,
        )
        return self.resolved_allowed_cards(company_id, "owner")

    def write_audit_log(
        self,
        actor_user_id: str,
        tenant_id: str | None,
        action: str,
        target_type: str,
        target_id: str | None = None,
        before_json: Any = None,
        after_json: Any = None,
    ) -> None:
        try:
            self._post(
                "audit_logs",
                {
                    "actor_user_id": actor_user_id,
                    "tenant_id": tenant_id,
                    "action": action,
                    "target_type": target_type,
                    "target_id": target_id,
                    "before_json": before_json,
                    "after_json": after_json,
                },
            )
        except HTTPException:
            # Never break the main write if audit write fails transiently
            pass

    def list_audit_logs(self, limit: int = 100) -> list[AuditLogEntry]:
        rows = self._get(
            "audit_logs",
            "id,actor_user_id,tenant_id,action,target_type,target_id,before_json,after_json,created_at",
            order="created_at.desc",
            limit=limit,
            tenant_filter=False,
        )
        return [AuditLogEntry.model_validate(row) for row in rows]

    # ------------------------------------------------------------------ App Releases
    def latest_app_release(self) -> PublicAppRelease | None:
        rows = self._get(
            "app_releases",
            "version_name,version_code,apk_url,sha256,file_size_mb,release_notes,min_supported_version_code,published_at",
            order="version_code.desc",
            limit=1,
            tenant_filter=False,
            filters={"is_latest": "eq.true"},
        )
        if not rows:
            rows = self._get(
                "app_releases",
                "version_name,version_code,apk_url,sha256,file_size_mb,release_notes,min_supported_version_code,published_at",
                order="version_code.desc",
                limit=1,
                tenant_filter=False,
            )
        if not rows:
            return None
        row = rows[0]
        pub = str(row.get("published_at") or "")
        return PublicAppRelease(
            versionName=str(row["version_name"]),
            versionCode=int(row["version_code"]),
            apkUrl=str(row["apk_url"]),
            sha256=str(row.get("sha256") or ""),
            fileSizeMb=float(row.get("file_size_mb") or 0),
            releaseDate=pub[:10] if pub else "",
            releaseNotes=list(row.get("release_notes") or []),
            minSupportedVersionCode=int(row.get("min_supported_version_code") or 1),
        )

    def list_app_releases(self) -> list[AppReleaseRecord]:
        rows = self._get(
            "app_releases",
            "id,version_name,version_code,apk_url,sha256,file_size_mb,release_notes,is_latest,min_supported_version_code,published_by,published_at",
            order="version_code.desc",
            tenant_filter=False,
        )
        return [AppReleaseRecord.model_validate(row) for row in rows]

    def publish_app_release(self, payload: AppReleaseCreate, actor_user_id: str) -> AppReleaseRecord:
        # Atomically demote previous latest releases
        self._patch("app_releases", {"is_latest": "eq.true"}, {"is_latest": False})
        row = self._post(
            "app_releases",
            {
                "version_name": payload.version_name.strip(),
                "version_code": payload.version_code,
                "apk_url": payload.apk_url.strip(),
                "sha256": payload.sha256.strip(),
                "file_size_mb": payload.file_size_mb,
                "min_supported_version_code": payload.min_supported_version_code,
                "release_notes": payload.release_notes,
                "is_latest": True,
                "published_by": actor_user_id,
            },
        )
        self.write_audit_log(
            actor_user_id=actor_user_id,
            tenant_id=None,
            action="app_release.published",
            target_type="app_release",
            target_id=str(row.get("id")),
            after_json=row,
        )
        return AppReleaseRecord.model_validate(row)

    # ------------------------------------------------------------------ Tenant Data CRUD
    def customers(self) -> list[Customer]:
        rows = self._get(
            "customers",
            "id,name,status,industry,health_score,next_follow_up_at,annual_value",
            order="created_at.desc",
        )
        return [Customer.model_validate(row) for row in rows]

    def create_customer(self, payload: CustomerCreate) -> Customer:
        body: dict[str, Any] = {
            "tenant_id": self._require_tenant(),
            "name": payload.name.strip(),
            "industry": payload.industry.strip(),
            "status": payload.status,
            "health_score": payload.health_score,
        }
        if payload.next_follow_up_at is not None:
            body["next_follow_up_at"] = payload.next_follow_up_at.isoformat()
        if payload.annual_value:
            body["annual_value"] = payload.annual_value
        row = self._post("customers", body)
        return Customer.model_validate(row)

    def update_customer(self, customer_id: str, payload: CustomerUpdate) -> Customer:
        updates = payload.model_dump(exclude_unset=True, exclude_none=True)
        row = self._patch_tenant_record("customers", customer_id, updates)
        return Customer.model_validate(row)

    def delete_customer(self, customer_id: str) -> None:
        self._delete_tenant_record("customers", customer_id)

    def tasks(self) -> list[Task]:
        rows = self._get(
            "tasks",
            "id,title,description,status,priority,assignee,due_at,project_id,customer_id,channel_id,source_message_id,labels,estimate_hours,position",
            order="due_at.asc",
        )
        return [Task.model_validate(row) for row in rows]

    def create_task(self, payload: TaskCreate) -> Task:
        body: dict[str, Any] = {
            "tenant_id": self._require_tenant(),
            "title": payload.title.strip(),
            "status": payload.status,
            "priority": payload.priority,
            "assignee": payload.assignee.strip(),
            "due_at": payload.due_at.isoformat(),
        }
        if payload.description:
            body["description"] = payload.description.strip()
        if payload.project_id:
            body["project_id"] = payload.project_id
        if payload.customer_id:
            body["customer_id"] = payload.customer_id
        if payload.channel_id:
            body["channel_id"] = payload.channel_id
        if payload.source_message_id:
            body["source_message_id"] = payload.source_message_id
        if payload.labels:
            body["labels"] = payload.labels
        if payload.estimate_hours is not None:
            body["estimate_hours"] = payload.estimate_hours
        row = self._post("tasks", body)
        return Task.model_validate(row)

    def update_task(self, task_id: str, payload: TaskUpdate) -> Task:
        updates = payload.model_dump(exclude_unset=True, exclude_none=True)
        if "due_at" in updates:
            updates["due_at"] = updates["due_at"].isoformat()
        row = self._patch_tenant_record("tasks", task_id, updates)
        return Task.model_validate(row)

    def delete_task(self, task_id: str) -> None:
        self._delete_tenant_record("tasks", task_id)

    def defects(self) -> list[Defect]:
        rows = self._get(
            "defects",
            "id,title,description,severity,status,reporter_id,reporter_name,assignee_name,repro_steps,expected_behavior,actual_behavior,environment,linked_channel_id,linked_task_id,project_id,customer_id,source_message_id,target_date,created_at,updated_at",
            order="created_at.desc",
        )
        return [Defect.model_validate(row) for row in rows]

    def defect_by_id(self, defect_id: str) -> Defect | None:
        rows = self._get(
            "defects",
            "id,title,description,severity,status,reporter_id,reporter_name,assignee_name,repro_steps,expected_behavior,actual_behavior,environment,linked_channel_id,linked_task_id,project_id,customer_id,source_message_id,target_date,created_at,updated_at",
            limit=1,
            filters={"id": f"eq.{quote(defect_id, safe='')}"},
        )
        return Defect.model_validate(rows[0]) if rows else None

    def create_defect(self, payload: DefectCreate, reporter_id: str, reporter_name: str) -> Defect:
        body: dict[str, Any] = {
            "tenant_id": self._require_tenant(),
            "title": payload.title.strip(),
            "description": payload.description.strip(),
            "severity": payload.severity,
            "status": "assigned" if payload.assignee_name else "open",
            "reporter_id": reporter_id,
            "reporter_name": reporter_name,
            "assignee_name": payload.assignee_name.strip() if payload.assignee_name else None,
            "repro_steps": payload.repro_steps.strip() if payload.repro_steps else None,
            "environment": payload.environment.strip() if payload.environment else None,
            "linked_channel_id": payload.linked_channel_id,
        }
        if payload.expected_behavior:
            body["expected_behavior"] = payload.expected_behavior.strip()
        if payload.actual_behavior:
            body["actual_behavior"] = payload.actual_behavior.strip()
        if payload.project_id:
            body["project_id"] = payload.project_id
        if payload.customer_id:
            body["customer_id"] = payload.customer_id
        if payload.source_message_id:
            body["source_message_id"] = payload.source_message_id
        if payload.target_date is not None:
            body["target_date"] = payload.target_date.isoformat()
        row = self._post("defects", body)
        return Defect.model_validate(row)

    def update_defect(self, defect_id: str, payload: DefectUpdate) -> Defect:
        updates = payload.model_dump(exclude_unset=True, exclude_none=True)
        row = self._patch_tenant_record("defects", defect_id, updates)
        return Defect.model_validate(row)

    def delete_defect(self, defect_id: str) -> None:
        self._delete_tenant_record("defects", defect_id)

    def member(self) -> MeResponse:
        rows = self._get("workspace_members", "user_id,display_name,email,role,department", limit=1)
        if not rows:
            raise HTTPException(status_code=404, detail="Workspace member was not found")
        row = rows[0]
        return MeResponse(
            user_id=str(row["user_id"]),
            email=str(row.get("email") or ""),
            display_name=str(row["display_name"]),
            role=str(row["role"]),
            department=row.get("department"),
            tenant=TenantContext(tenant_id=self._require_tenant(), is_demo=False, source="supabase"),
        )

    def members(self) -> list[TeamMember]:
        rows = self._get(
            "workspace_members",
            "id,user_id,display_name,full_name,email,role,department,status",
            order="created_at.asc",
        )
        return [
            TeamMember(
                id=str(row["id"]) if row.get("id") is not None else None,
                user_id=str(row["user_id"]),
                display_name=str(row.get("full_name") or row["display_name"]),
                email=str(row["email"]),
                role=str(row["role"]),
                department=row.get("department"),
                status=str(row.get("status") or "active"),
            )
            for row in rows
        ]

    def member_by_id(self, member_id: str) -> dict[str, Any] | None:
        rows = self._get(
            "workspace_members",
            "id,tenant_id,user_id,auth_user_id,display_name,full_name,email,role,department,status",
            limit=1,
            filters={"id": f"eq.{quote(member_id, safe='')}"},
        )
        return rows[0] if rows else None

    def create_team_member(
        self,
        *,
        email: str,
        full_name: str,
        role: str,
        department: str | None,
        auth_user_id: str | None,
        status: str,
        actor_user_id: str,
    ) -> TeamMember:
        tenant_id = self._require_tenant()
        company = self.company_by_id(tenant_id)
        max_members = int(company.get("max_members") or 25) if company else 25
        current_members = self._get(
            "workspace_members",
            "id,status",
            filters={"status": "neq.disabled"},
        )
        if len(current_members) >= max_members:
            raise HTTPException(
                status_code=403,
                detail=f"Company member limit ({max_members}) reached. Ask Super Admin to raise max_members.",
            )

        clean_email = email.strip().lower()
        clean_name = full_name.strip()
        row = self._post(
            "workspace_members",
            {
                "tenant_id": tenant_id,
                "user_id": auth_user_id or f"invited-{clean_email.split('@')[0]}",
                "auth_user_id": auth_user_id,
                "display_name": clean_name,
                "full_name": clean_name,
                "email": clean_email,
                "role": role,
                "department": department.strip() if department else None,
                "status": status,
            },
        )
        self.write_audit_log(
            actor_user_id=actor_user_id,
            tenant_id=tenant_id,
            action="member.invited",
            target_type="workspace_member",
            target_id=str(row.get("id")),
            after_json={"email": clean_email, "role": role, "department": department, "status": status},
        )
        return TeamMember(
            id=str(row["id"]) if row.get("id") is not None else None,
            user_id=str(row["user_id"]),
            display_name=str(row.get("full_name") or row["display_name"]),
            email=str(row["email"]),
            role=str(row["role"]),
            department=row.get("department"),
            status=str(row.get("status") or status),
        )

    def update_team_member(
        self,
        member_id: str,
        updates: dict[str, Any],
        actor_user_id: str,
    ) -> TeamMember:
        existing = self.member_by_id(member_id)
        if not existing:
            raise HTTPException(status_code=404, detail="Team member was not found")
        if str(existing.get("role")) == "owner" and (
            updates.get("role") not in (None, "owner") or updates.get("status") == "disabled"
        ):
            raise HTTPException(status_code=403, detail="Company owner cannot be demoted or disabled")
        if "full_name" in updates:
            updates["display_name"] = updates["full_name"]
        row = self._patch_tenant_record("workspace_members", member_id, updates)
        self.write_audit_log(
            actor_user_id=actor_user_id,
            tenant_id=self._require_tenant(),
            action="member.updated",
            target_type="workspace_member",
            target_id=member_id,
            before_json={"role": existing.get("role"), "status": existing.get("status"), "department": existing.get("department")},
            after_json=updates,
        )
        return TeamMember(
            id=str(row["id"]) if row.get("id") is not None else None,
            user_id=str(row["user_id"]),
            display_name=str(row.get("full_name") or row["display_name"]),
            email=str(row["email"]),
            role=str(row["role"]),
            department=row.get("department"),
            status=str(row.get("status") or "active"),
        )

    def delete_team_member(self, member_id: str, actor_user_id: str) -> None:
        existing = self.member_by_id(member_id)
        if not existing:
            raise HTTPException(status_code=404, detail="Team member was not found")
        if str(existing.get("role")) == "owner":
            raise HTTPException(status_code=403, detail="Company owner cannot be removed")
        if existing.get("auth_user_id") and str(existing["auth_user_id"]) == actor_user_id:
            raise HTTPException(status_code=403, detail="You cannot remove your own account")
        self._delete_tenant_record("workspace_members", member_id)
        self.write_audit_log(
            actor_user_id=actor_user_id,
            tenant_id=self._require_tenant(),
            action="member.removed",
            target_type="workspace_member",
            target_id=member_id,
            before_json={"email": existing.get("email"), "role": existing.get("role")},
        )

    def workspace(self) -> Workspace:
        rows = self._get(
            "tenants",
            "id,name,slug,business_model,status",
            limit=1,
            tenant_filter=False,
            filters={"id": f"eq.{quote(self._require_tenant(), safe='')}"},
        )
        if not rows:
            raise HTTPException(status_code=404, detail="Workspace was not found")
        return Workspace.model_validate(rows[0])

    def channels(self) -> list[Channel]:
        rows = self._get("channels", "id,name,channel_type,description", order="created_at.asc")
        return [Channel.model_validate(row) for row in rows]

    def create_channel(self, payload: ChannelCreate) -> Channel:
        row = self._post(
            "channels",
            {
                "tenant_id": self._require_tenant(),
                "name": payload.name.strip().lower(),
                "channel_type": payload.channel_type,
                "description": payload.description.strip() if payload.description else None,
            },
        )
        return Channel.model_validate(row)

    def messages(self, channel_id: str) -> list[Message]:
        rows = self._get(
            "messages",
            "id,channel_id,sender_id,sender_name,body,parent_message_id,edited_at,is_deleted,is_pinned,created_at",
            order="created_at.asc",
            limit=200,
            filters={"channel_id": f"eq.{quote(channel_id, safe='')}"},
        )
        return [Message.model_validate(row) for row in rows]

    def create_message(
        self,
        channel_id: str,
        sender_id: str,
        sender_name: str,
        body: str,
        parent_message_id: str | None = None,
    ) -> Message:
        ch_rows = self._get("channels", "id", limit=1, filters={"id": f"eq.{quote(channel_id, safe='')}"})
        if not ch_rows:
            raise HTTPException(status_code=404, detail="Channel was not found")
        payload: dict[str, Any] = {
            "tenant_id": self._require_tenant(),
            "channel_id": channel_id,
            "sender_id": sender_id,
            "sender_name": sender_name,
            "body": body.strip(),
        }
        if parent_message_id:
            payload["parent_message_id"] = parent_message_id
        row = self._post("messages", payload)
        return Message.model_validate(row)

    def calendar_events(self) -> list[CalendarEvent]:
        rows = self._get(
            "calendar_events",
            "id,title,description,starts_at,ends_at,location,meeting_url,provider,project_id,customer_id",
            order="starts_at.asc",
        )
        return [CalendarEvent.model_validate(row) for row in rows]

    def create_calendar_event(self, payload: CalendarEventCreate) -> CalendarEvent:
        body: dict[str, Any] = {
            "tenant_id": self._require_tenant(),
            "title": payload.title.strip(),
            "starts_at": payload.starts_at.isoformat(),
            "ends_at": payload.ends_at.isoformat(),
            "location": payload.location.strip() if payload.location else None,
            "provider": payload.provider.strip() or "internal",
        }
        if payload.description:
            body["description"] = payload.description.strip()
        if payload.meeting_url:
            body["meeting_url"] = payload.meeting_url.strip()
        if payload.project_id:
            body["project_id"] = payload.project_id
        if payload.customer_id:
            body["customer_id"] = payload.customer_id
        if payload.source_message_id:
            body["source_message_id"] = payload.source_message_id
        row = self._post("calendar_events", body)
        return CalendarEvent.model_validate(row)

    def delete_calendar_event(self, event_id: str) -> None:
        self._delete_tenant_record("calendar_events", event_id)

    def integrations(self) -> list[Integration]:
        rows = self._get("integration_connections", "provider,status,account_label,scopes", order="provider.asc")
        return [Integration.model_validate(row) for row in rows]
