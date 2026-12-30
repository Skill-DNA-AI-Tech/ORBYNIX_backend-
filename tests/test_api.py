from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
from datetime import datetime, timezone

from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.main import app
from app.models.schemas import (
    AppReleaseCreate,
    AppReleaseRecord,
    AuditLogEntry,
    CompanyCreate,
    CompanyResponse,
    CompanyUpdate,
    Customer,
    Defect,
    DefectCreate,
    DefectUpdate,
    PublicAppRelease,
    ResolvedCard,
    Task,
    TeamMember,
    TenantCardUpdate,
)

TEST_JWT_SECRET = "super-secret-test-jwt-key-for-orbynix-unit-tests-only"
client = TestClient(app)


def make_jwt(sub: str, email: str, name: str = "Test User", exp_offset: int = 3600) -> str:
    def b64(data: bytes) -> str:
        return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")

    header = b64(json.dumps({"alg": "HS256", "typ": "JWT"}).encode())
    payload = b64(
        json.dumps(
            {
                "sub": sub,
                "email": email,
                "aud": "authenticated",
                "iss": "https://example.supabase.co/auth/v1",
                "exp": int(time.time()) + exp_offset,
                "user_metadata": {"full_name": name},
            }
        ).encode()
    )
    sig = b64(hmac.new(TEST_JWT_SECRET.encode(), f"{header}.{payload}".encode("ascii"), hashlib.sha256).digest())
    return f"{header}.{payload}.{sig}"


def auth_headers(sub: str, email: str, name: str = "Test User") -> dict[str, str]:
    return {"Authorization": f"Bearer {make_jwt(sub, email, name)}"}


class FakeState:
    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        self.admins = {"super-admin-1"}
        self.members = {
            "owner-1": {"tenant_id": "tenant-a", "email": "owner@a.com", "full_name": "Olivia Owner", "role": "owner", "department": "Exec"},
            "dev-1": {"tenant_id": "tenant-a", "email": "dev@a.com", "full_name": "Dev Dan", "role": "developer", "department": "Engineering"},
            "tester-1": {"tenant_id": "tenant-a", "email": "qa@a.com", "full_name": "Tess Tester", "role": "tester", "department": "QA"},
            "manager-1": {"tenant_id": "tenant-a", "email": "mgr@a.com", "full_name": "Max Manager", "role": "manager", "department": "Delivery"},
            "owner-b": {"tenant_id": "tenant-b", "email": "owner@b.com", "full_name": "Bob B", "role": "owner", "department": "Exec"},
            "super-admin-1": {"tenant_id": "tenant-a", "email": "super@orbynix.app", "full_name": "Super Admin", "role": "owner", "department": "Platform"},
        }
        self.companies = {
            "tenant-a": {"id": "tenant-a", "name": "Alpha Corp", "slug": "alpha", "business_model": "corporate_office", "status": "active", "max_members": 25},
            "tenant-b": {"id": "tenant-b", "name": "Beta Ltd", "slug": "beta", "business_model": "corporate_office", "status": "active", "max_members": 25},
        }
        self.cards: dict[tuple[str, str], dict] = {}
        for tid in ("tenant-a", "tenant-b"):
            for key in ("overview", "connect_chat", "projects_tasks", "defects_qa", "calendar", "customers_crm", "team_members", "reports", "settings"):
                self.cards[(tid, key)] = {
                    "module_key": key,
                    "is_enabled": True,
                    "custom_title": None,
                    "custom_description": None,
                    "sort_order": 10,
                    "can_view": True,
                    "can_create": True,
                    "can_edit": True,
                    "can_delete": True,
                }
        self.tasks = {
            "task-a": {"tenant_id": "tenant-a", "obj": Task(id="task-a", title="Alpha task", status="todo", priority="high", assignee="Dev Dan", due_at=datetime(2026, 12, 30, tzinfo=timezone.utc))},
            "task-b": {"tenant_id": "tenant-b", "obj": Task(id="task-b", title="Beta secret task", status="todo", priority="urgent", assignee="Bob B", due_at=datetime(2026, 12, 30, tzinfo=timezone.utc))},
        }
        self.defects = {
            "def-a": {
                "tenant_id": "tenant-a",
                "obj": Defect(
                    id="def-a",
                    title="Login button misaligned",
                    description="Slightly off on narrow Android screens",
                    severity="high",
                    status="fixed",
                    reporter_id="tester-1",
                    reporter_name="Tess Tester",
                    assignee_name="Dev Dan",
                    created_at=datetime(2026, 12, 25, tzinfo=timezone.utc),
                    updated_at=datetime(2026, 12, 25, tzinfo=timezone.utc),
                ),
            }
        }
        self.releases: list[AppReleaseRecord] = []
        self.audit_logs: list[AuditLogEntry] = []


STATE = FakeState()


class FakeRepository:
    def __init__(self, settings, tenant_id: str | None = None) -> None:
        self.settings = settings
        self.tenant_id = tenant_id

    def is_platform_admin(self, user_id: str) -> bool:
        return user_id in STATE.admins

    def membership_for_auth_user(self, user_id: str, email: str):
        return STATE.members.get(user_id)

    def company_by_id(self, tenant_id: str):
        return STATE.companies.get(tenant_id)

    def tenant_card(self, tenant_id: str, module_key: str):
        return STATE.cards.get((tenant_id, module_key))

    def resolved_allowed_cards(self, tenant_id: str, role: str) -> list[ResolvedCard]:
        from app.core.presets import role_allows

        out = []
        for (tid, key), c in STATE.cards.items():
            if tid != tenant_id:
                continue
            enabled = bool(c["is_enabled"])
            out.append(
                ResolvedCard(
                    key=key,
                    title=c.get("custom_title") or key,
                    description=c.get("custom_description") or "",
                    category="core",
                    route_web="/",
                    route_mobile="Overview",
                    sort_order=int(c["sort_order"]),
                    is_enabled=enabled,
                    can_view=enabled and bool(c["can_view"]) and role_allows(role, key, "view"),
                    can_create=enabled and bool(c["can_create"]) and role_allows(role, key, "create"),
                    can_edit=enabled and bool(c["can_edit"]) and role_allows(role, key, "edit"),
                    can_delete=enabled and bool(c["can_delete"]) and role_allows(role, key, "delete"),
                )
            )
        return out

    def customers(self) -> list[Customer]:
        return [Customer(id="cust-1", name="Acme", status="active", industry="Tech", health_score=90)]

    def tasks(self) -> list[Task]:
        return [row["obj"] for row in STATE.tasks.values() if row["tenant_id"] == self.tenant_id]

    def update_task(self, task_id: str, payload):
        from fastapi import HTTPException

        row = STATE.tasks.get(task_id)
        if not row or row["tenant_id"] != self.tenant_id:
            raise HTTPException(status_code=404, detail="Record was not found")
        obj = row["obj"].model_copy(update=payload.model_dump(exclude_unset=True, exclude_none=True))
        row["obj"] = obj
        return obj

    def delete_task(self, task_id: str) -> None:
        from fastapi import HTTPException

        row = STATE.tasks.get(task_id)
        if not row or row["tenant_id"] != self.tenant_id:
            raise HTTPException(status_code=404, detail="Record was not found")
        del STATE.tasks[task_id]

    def defects(self) -> list[Defect]:
        return [row["obj"] for row in STATE.defects.values() if row["tenant_id"] == self.tenant_id]

    def defect_by_id(self, defect_id: str) -> Defect | None:
        row = STATE.defects.get(defect_id)
        if not row or row["tenant_id"] != self.tenant_id:
            return None
        return row["obj"]

    def create_defect(self, payload: DefectCreate, reporter_id: str, reporter_name: str) -> Defect:
        d = Defect(
            id="def-new",
            title=payload.title,
            description=payload.description,
            severity=payload.severity,
            status="open",
            reporter_id=reporter_id,
            reporter_name=reporter_name,
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )
        STATE.defects[d.id] = {"tenant_id": self.tenant_id, "obj": d}
        return d

    def update_defect(self, defect_id: str, payload: DefectUpdate) -> Defect:
        row = STATE.defects[defect_id]
        updated = row["obj"].model_copy(update=payload.model_dump(exclude_unset=True, exclude_none=True))
        row["obj"] = updated
        return updated

    def list_companies(self) -> list[CompanyResponse]:
        return [CompanyResponse(id=c["id"], name=c["name"], slug=c["slug"], business_model=c["business_model"], status=c["status"], max_members=c["max_members"], member_count=1) for c in STATE.companies.values()]

    def create_company_with_owner(self, payload: CompanyCreate, owner_auth_user_id=None, actor_user_id=None) -> CompanyResponse:
        cid = "tenant-new"
        STATE.companies[cid] = {"id": cid, "name": payload.name, "slug": cid, "business_model": payload.business_model, "status": payload.status, "max_members": payload.max_members}
        return CompanyResponse(id=cid, name=payload.name, slug=cid, business_model=payload.business_model, status=payload.status, max_members=payload.max_members, member_count=0)

    def update_company(self, company_id: str, payload: CompanyUpdate, actor_user_id: str) -> CompanyResponse:
        c = STATE.companies[company_id]
        c.update(payload.model_dump(exclude_unset=True, exclude_none=True))
        return CompanyResponse(id=c["id"], name=c["name"], slug=c["slug"], business_model=c["business_model"], status=c["status"], max_members=c["max_members"])

    def update_tenant_cards(self, company_id: str, cards: list[TenantCardUpdate], actor_user_id: str) -> list[ResolvedCard]:
        for card in cards:
            existing = STATE.cards[(company_id, card.module_key)]
            existing.update(card.model_dump(exclude_unset=True))
        STATE.audit_logs.append(
            AuditLogEntry(id="log-1", actor_user_id=actor_user_id, tenant_id=company_id, action="company.cards_updated", target_type="tenant_module_cards", target_id=company_id, created_at=datetime.now(timezone.utc))
        )
        return self.resolved_allowed_cards(company_id, "owner")

    def latest_app_release(self) -> PublicAppRelease | None:
        if not STATE.releases:
            return None
        r = max(STATE.releases, key=lambda x: x.version_code)
        return PublicAppRelease(
            versionName=r.version_name,
            versionCode=r.version_code,
            apkUrl=r.apk_url,
            sha256=r.sha256,
            fileSizeMb=r.file_size_mb,
            releaseDate="2026-12-25",
            releaseNotes=r.release_notes,
            minSupportedVersionCode=r.min_supported_version_code,
        )

    def publish_app_release(self, payload: AppReleaseCreate, actor_user_id: str) -> AppReleaseRecord:
        rec = AppReleaseRecord(
            id=f"rel-{payload.version_code}",
            version_name=payload.version_name,
            version_code=payload.version_code,
            apk_url=payload.apk_url,
            sha256=payload.sha256,
            file_size_mb=payload.file_size_mb,
            release_notes=payload.release_notes,
            is_latest=True,
            min_supported_version_code=payload.min_supported_version_code,
            published_by=actor_user_id,
            published_at=datetime.now(timezone.utc),
        )
        STATE.releases.append(rec)
        return rec

    def list_app_releases(self) -> list[AppReleaseRecord]:
        return list(STATE.releases)

    def list_audit_logs(self) -> list[AuditLogEntry]:
        return list(STATE.audit_logs)

    def members(self) -> list[TeamMember]:
        return [
            TeamMember(
                id=f"mem-{uid}",
                user_id=uid,
                display_name=m["full_name"],
                email=m["email"],
                role=m["role"],
                department=m.get("department"),
                status="active",
            )
            for uid, m in STATE.members.items()
            if m["tenant_id"] == self.tenant_id
        ]

    def create_team_member(self, *, email, full_name, role, department, auth_user_id, status, actor_user_id) -> TeamMember:
        from fastapi import HTTPException

        company = STATE.companies[self.tenant_id or "tenant-a"]
        current = [m for m in STATE.members.values() if m["tenant_id"] == self.tenant_id]
        if len(current) >= int(company["max_members"]):
            raise HTTPException(status_code=403, detail="Company member limit reached")
        uid = auth_user_id or "invited-1"
        STATE.members[uid] = {
            "tenant_id": self.tenant_id,
            "email": email.lower(),
            "full_name": full_name,
            "role": role,
            "department": department,
        }
        return TeamMember(id=f"mem-{uid}", user_id=uid, display_name=full_name, email=email.lower(), role=role, department=department, status=status)

    def update_team_member(self, member_id: str, updates: dict, actor_user_id: str) -> TeamMember:
        from fastapi import HTTPException

        uid = member_id.removeprefix("mem-")
        m = STATE.members.get(uid)
        if not m or m["tenant_id"] != self.tenant_id:
            raise HTTPException(status_code=404, detail="Team member was not found")
        if m["role"] == "owner" and (updates.get("role") not in (None, "owner") or updates.get("status") == "disabled"):
            raise HTTPException(status_code=403, detail="Company owner cannot be demoted or disabled")
        m.update(updates)
        return TeamMember(id=member_id, user_id=uid, display_name=m["full_name"], email=m["email"], role=m["role"], department=m.get("department"), status=m.get("status", "active"))

    def delete_team_member(self, member_id: str, actor_user_id: str) -> None:
        from fastapi import HTTPException

        uid = member_id.removeprefix("mem-")
        m = STATE.members.get(uid)
        if not m or m["tenant_id"] != self.tenant_id:
            raise HTTPException(status_code=404, detail="Team member was not found")
        if m["role"] == "owner":
            raise HTTPException(status_code=403, detail="Company owner cannot be removed")
        del STATE.members[uid]

    def module_catalog(self):
        from app.core.presets import MODULE_CATALOG_SEED
        from app.models.schemas import ModuleCatalogItem

        return [ModuleCatalogItem.model_validate(item) for item in MODULE_CATALOG_SEED]


def configure(monkeypatch) -> None:
    STATE.reset()
    monkeypatch.setenv("ORBYNIX_SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setenv("ORBYNIX_SUPABASE_SERVICE_ROLE_KEY", "test-service-role-key")
    monkeypatch.setenv("ORBYNIX_SUPABASE_JWT_SECRET", TEST_JWT_SECRET)
    get_settings.cache_clear()
    monkeypatch.setattr("app.core.auth.SupabaseRepository", FakeRepository)
    monkeypatch.setattr("app.api.routes.SupabaseRepository", FakeRepository)
    monkeypatch.setattr("app.services.dashboard.SupabaseRepository", FakeRepository)


def test_health_is_public() -> None:
    res = client.get("/health", headers={"X-Request-ID": "req-1"})
    assert res.status_code == 200
    assert res.headers["X-Request-ID"] == "req-1"


def test_unauthenticated_calls_return_401(monkeypatch) -> None:
    configure(monkeypatch)
    assert client.get("/api/v1/me").status_code == 401
    assert client.get("/api/v1/overview").status_code == 401
    assert client.get("/api/v1/tasks").status_code == 401
    assert client.get("/api/v1/defects").status_code == 401
    assert client.get("/api/v1/super-admin/companies").status_code == 401


def test_non_super_admin_cannot_access_super_admin_routes(monkeypatch) -> None:
    configure(monkeypatch)
    res = client.get("/api/v1/super-admin/companies", headers=auth_headers("owner-1", "owner@a.com"))
    assert res.status_code == 403


def test_disabled_card_returns_403_even_for_owner(monkeypatch) -> None:
    configure(monkeypatch)
    STATE.cards[("tenant-a", "projects_tasks")]["is_enabled"] = False
    res = client.get("/api/v1/tasks", headers=auth_headers("owner-1", "owner@a.com"))
    assert res.status_code == 403


def test_readonly_card_blocks_patch_and_delete(monkeypatch) -> None:
    configure(monkeypatch)
    STATE.cards[("tenant-a", "projects_tasks")]["can_edit"] = False
    STATE.cards[("tenant-a", "projects_tasks")]["can_delete"] = False
    headers = auth_headers("owner-1", "owner@a.com")
    assert client.patch("/api/v1/tasks/task-a", json={"status": "done"}, headers=headers).status_code == 403
    assert client.delete("/api/v1/tasks/task-a", headers=headers).status_code == 403


def test_cross_tenant_mutation_is_blocked(monkeypatch) -> None:
    configure(monkeypatch)
    headers_a = {**auth_headers("owner-1", "owner@a.com"), "X-Tenant-ID": "tenant-b"}
    listed = client.get("/api/v1/tasks?tenant_id=tenant-b", headers=headers_a)
    assert listed.status_code == 200
    assert listed.json()["tenant"]["tenant_id"] == "tenant-a"
    assert all(item["id"] != "task-b" for item in listed.json()["items"])
    assert client.patch("/api/v1/tasks/task-b", json={"status": "done"}, headers=headers_a).status_code == 404
    assert client.delete("/api/v1/tasks/task-b", headers=headers_a).status_code == 404


def test_developer_cannot_verify_or_close_defect_but_tester_can(monkeypatch) -> None:
    configure(monkeypatch)
    dev_res = client.patch(
        "/api/v1/defects/def-a",
        json={"status": "verified"},
        headers=auth_headers("dev-1", "dev@a.com", "Dev Dan"),
    )
    assert dev_res.status_code == 403

    tester_res = client.patch(
        "/api/v1/defects/def-a",
        json={"status": "verified"},
        headers=auth_headers("tester-1", "qa@a.com", "Tess Tester"),
    )
    assert tester_res.status_code == 200
    assert tester_res.json()["status"] == "verified"


def test_super_admin_publishes_release_and_public_endpoint_returns_it(monkeypatch) -> None:
    configure(monkeypatch)
    pub = client.post(
        "/api/v1/super-admin/app-releases",
        json={
            "version_name": "1.1.0",
            "version_code": 2,
            "apk_url": "https://cdn.orbynix.app/orbynix-1.1.0.apk",
            "sha256": "abc123",
            "file_size_mb": 24.5,
            "release_notes": ["Added Defects QA", "Dynamic Super Admin cards"],
        },
        headers=auth_headers("super-admin-1", "super@orbynix.app", "Super Admin"),
    )
    assert pub.status_code == 201

    latest = client.get("/api/v1/app-release/latest")
    assert latest.status_code == 200
    assert latest.json()["versionName"] == "1.1.0"
    assert latest.json()["versionCode"] == 2


def test_owner_can_invite_update_and_remove_team_member(monkeypatch) -> None:
    configure(monkeypatch)
    monkeypatch.setattr(
        "app.api.routes.supabase_auth_signup",
        lambda settings, email, password, full_name: {"id": "new-dev-uid", "email": email},
    )
    owner_headers = auth_headers("owner-1", "owner@a.com", "Olivia Owner")

    invited = client.post(
        "/api/v1/members",
        json={
            "email": "newdev@a.com",
            "full_name": "Nina Dev",
            "role": "developer",
            "department": "Engineering",
            "temporary_password": "TempPassword123!",
        },
        headers=owner_headers,
    )
    assert invited.status_code == 201
    member_id = invited.json()["id"]
    assert invited.json()["role"] == "developer"
    assert invited.json()["status"] == "active"

    updated = client.patch(
        f"/api/v1/members/{member_id}",
        json={"role": "tester", "department": "QA"},
        headers=owner_headers,
    )
    assert updated.status_code == 200
    assert updated.json()["role"] == "tester"
    assert updated.json()["department"] == "QA"

    # Developer cannot invite or delete members
    dev_headers = auth_headers("dev-1", "dev@a.com", "Dev Dan")
    assert client.post(
        "/api/v1/members",
        json={"email": "x@a.com", "full_name": "X", "role": "member", "temporary_password": "TempPassword123!"},
        headers=dev_headers,
    ).status_code == 403
    assert client.delete(f"/api/v1/members/{member_id}", headers=dev_headers).status_code == 403

    # Owner cannot remove self/owner or cross-tenant member
    assert client.delete("/api/v1/members/mem-owner-1", headers=owner_headers).status_code == 403
    assert client.delete("/api/v1/members/mem-owner-b", headers=owner_headers).status_code == 404

    # Owner can remove regular member
    assert client.delete(f"/api/v1/members/{member_id}", headers=owner_headers).status_code == 204


def test_member_invite_enforces_company_max_members(monkeypatch) -> None:
    configure(monkeypatch)
    STATE.companies["tenant-a"]["max_members"] = len([m for m in STATE.members.values() if m["tenant_id"] == "tenant-a"])
    monkeypatch.setattr(
        "app.api.routes.supabase_auth_invite_user",
        lambda settings, email, full_name, redirect_to=None: {"id": "inv-uid"},
    )
    res = client.post(
        "/api/v1/members",
        json={"email": "over@a.com", "full_name": "Over Limit", "role": "member"},
        headers=auth_headers("owner-1", "owner@a.com", "Olivia Owner"),
    )
    assert res.status_code == 403


def test_forgot_password_is_public_and_generic(monkeypatch) -> None:
    configure(monkeypatch)
    monkeypatch.setattr("app.api.routes.supabase_auth_forgot_password", lambda settings, email, redirect_to=None: None)
    res = client.post("/api/v1/auth/forgot-password", json={"email": "nobody@example.com"})
    assert res.status_code == 200
    assert "reset link" in res.json()["message"].lower()


def test_comma_separated_cors_origins_env_parses_cleanly(monkeypatch) -> None:
    from app.core.config import Settings

    monkeypatch.setenv(
        "ORBYNIX_CORS_ORIGINS",
        "https://orbynix-frontend.example.workers.dev/, http://localhost:3000",
    )
    parsed = Settings()
    assert parsed.cors_origins == [
        "https://orbynix-frontend.example.workers.dev",
        "http://localhost:3000",
    ]

    monkeypatch.setenv(
        "ORBYNIX_CORS_ORIGINS",
        '["https://app.orbynix.com/","http://localhost:5173"]',
    )
    parsed_json = Settings()
    assert parsed_json.cors_origins == [
        "https://app.orbynix.com",
        "http://localhost:5173",
    ]


class FakePhase2Service:
    def __init__(self, settings, tenant_id: str) -> None:
        self.settings = settings
        self.tenant_id = tenant_id
        self.base_url = "https://example.supabase.co/rest/v1"

    def _check_tenant(self, tenant_map: dict, record_id: str, label: str = "Record") -> dict:
        from fastapi import HTTPException

        row = tenant_map.get(record_id)
        if not row or row.get("tenant_id") != self.tenant_id:
            raise HTTPException(status_code=404, detail=f"{label} was not found")
        return row

    def ensure_record_in_tenant(self, table: str, record_id: str, label: str = "Record") -> None:
        if table == "tasks":
            self._check_tenant(STATE.tasks, record_id, label)
        elif table == "customers":
            self._check_tenant(P2_STATE["customers"], record_id, label)
        elif table == "projects":
            self._check_tenant(P2_STATE["projects"], record_id, label)
        elif table == "defects":
            self._check_tenant(STATE.defects, record_id, label)

    def _post(self, table: str, body: dict) -> dict:
        return {"id": f"{table}-1", **body}

    def actionable_overview(self, user_id: str, display_name: str) -> dict:
        tasks = [r["obj"] for r in STATE.tasks.values() if r["tenant_id"] == self.tenant_id]
        defects = [r["obj"] for r in STATE.defects.values() if r["tenant_id"] == self.tenant_id]
        notifs = self.list_notifications(user_id)
        return {
            "metrics": {
                "open_tasks": len(tasks),
                "my_open_tasks": sum(1 for t in tasks if display_name.lower() in t.assignee.lower()),
                "overdue_items": 0,
                "active_defects": len(defects),
                "unread_notifications": sum(1 for n in notifs if not n["is_read"]),
                "todays_meetings": 1,
            },
            "focus": [t.title for t in tasks],
            "focus_items": [{"id": f"task-{t.id}", "kind": "task", "title": t.title, "subtitle": t.status, "href": "/tasks"} for t in tasks],
        }

    def global_search(self, q: str) -> dict:
        needle = q.lower()
        tasks = [
            {"id": r["obj"].id, "title": r["obj"].title, "subtitle": r["obj"].status, "href": "/tasks"}
            for r in STATE.tasks.values()
            if r["tenant_id"] == self.tenant_id and needle in r["obj"].title.lower()
        ]
        return {"tasks": tasks, "defects": [], "customers": [], "messages": [], "events": [], "members": []}

    def list_notifications(self, user_id: str) -> list[dict]:
        return [n for n in P2_STATE["notifications"].values() if n["tenant_id"] == self.tenant_id and n["recipient_user_id"] == user_id]

    def mark_notification_read(self, notification_id: str, user_id: str) -> dict:
        from fastapi import HTTPException

        n = P2_STATE["notifications"].get(notification_id)
        if not n or n["tenant_id"] != self.tenant_id or n["recipient_user_id"] != user_id:
            raise HTTPException(status_code=404, detail="Notification not found")
        n["is_read"] = True
        return n

    def list_projects(self) -> list[dict]:
        return [p for p in P2_STATE["projects"].values() if p["tenant_id"] == self.tenant_id]

    def create_comment(self, entity_type: str, entity_id: str, author_id: str, author_name: str, body: str) -> dict:
        if entity_type == "task":
            self.ensure_record_in_tenant("tasks", entity_id, "Task")
        elif entity_type == "defect":
            self.ensure_record_in_tenant("defects", entity_id, "Defect")
        return {"id": "cmt-1", "entity_type": entity_type, "entity_id": entity_id, "author_id": author_id, "author_name": author_name, "body": body}

    def calendar_feed(self) -> list[dict]:
        return [
            {"id": "ev-a", "layer": "event", "title": f"{self.tenant_id} Standup", "starts_at": "2026-12-30T10:00:00+00:00", "ends_at": "2026-12-30T10:30:00+00:00", "href": "/calendar"},
        ]

    def export_ics(self) -> str:
        return "BEGIN:VCALENDAR\r\nVERSION:2.0\r\nPRODID:-//ORBYNIX//EN\r\nEND:VCALENDAR\r\n"

    def customer_workspace(self, customer_id: str) -> dict:
        self.ensure_record_in_tenant("customers", customer_id, "Customer")
        return {"contacts": [], "notes": [], "tasks": [], "defects": [], "events": [], "computed_health_score": 90, "health_factors": {"open_high_defects": 0, "overdue_tasks": 0, "recent_notes": 0}}

    def convert_defect_to_task(self, defect_id: str, actor_user_id: str, actor_name: str) -> dict:
        self.ensure_record_in_tenant("defects", defect_id, "Defect")
        d = STATE.defects[defect_id]["obj"]
        return {"id": "task-from-def", "title": f"[QA] {d.title}", "status": "todo", "assignee": actor_name}


P2_STATE: dict[str, dict] = {}


def reset_p2_state(monkeypatch) -> None:
    configure(monkeypatch)
    P2_STATE.clear()
    P2_STATE.update({
        "projects": {
            "proj-a": {"id": "proj-a", "tenant_id": "tenant-a", "name": "Alpha Launch", "key": "ALP"},
            "proj-b": {"id": "proj-b", "tenant_id": "tenant-b", "name": "Beta Secret", "key": "BET"},
        },
        "customers": {
            "cust-a": {"id": "cust-a", "tenant_id": "tenant-a", "name": "Acme A"},
            "cust-b": {"id": "cust-b", "tenant_id": "tenant-b", "name": "Secret B"},
        },
        "notifications": {
            "n-a": {"id": "n-a", "tenant_id": "tenant-a", "recipient_user_id": "owner-1", "title": "Alpha ping", "is_read": False},
            "n-b": {"id": "n-b", "tenant_id": "tenant-b", "recipient_user_id": "owner-b", "title": "Beta ping", "is_read": False},
        },
    })
    monkeypatch.setattr("app.api.phase2_routes.Phase2Service", FakePhase2Service)


def test_phase2_actionable_overview_search_and_meetings(monkeypatch) -> None:
    reset_p2_state(monkeypatch)
    headers_a = auth_headers("owner-1", "owner@a.com", "Olivia Owner")

    ov = client.get("/api/v1/overview/actionable", headers=headers_a)
    assert ov.status_code == 200
    assert ov.json()["metrics"]["unread_notifications"] == 1
    assert ov.json()["focus_items"][0]["title"] == "Alpha task"

    # Global search must never leak tenant-b tasks
    search = client.get("/api/v1/search?q=task", headers=headers_a)
    assert search.status_code == 200
    titles = [t["title"] for t in search.json()["tasks"]]
    assert "Alpha task" in titles
    assert "Beta secret task" not in titles

    # Instant meeting room link works
    meet = client.post("/api/v1/meetings/instant", headers=headers_a)
    assert meet.status_code == 200
    assert meet.json()["meeting_url"].startswith("https://meet.jit.si/orbynix-")

    # ICS export returns text/calendar
    ics = client.get("/api/v1/calendar/export.ics", headers=headers_a)
    assert ics.status_code == 200
    assert "BEGIN:VCALENDAR" in ics.text


def test_phase2_strict_two_tenant_isolation(monkeypatch) -> None:
    reset_p2_state(monkeypatch)
    headers_a = auth_headers("owner-1", "owner@a.com", "Olivia Owner")

    # Projects list isolated
    projs = client.get("/api/v1/projects", headers=headers_a)
    assert projs.status_code == 200
    assert [p["id"] for p in projs.json()["items"]] == ["proj-a"]

    # Notifications isolated
    assert client.post("/api/v1/notifications/n-b/read", headers=headers_a).status_code == 404
    assert client.post("/api/v1/notifications/n-a/read", headers=headers_a).status_code == 200

    # Cross-tenant comment, CRM contact/note, customer workspace, and defect conversion blocked
    assert client.post("/api/v1/comments", json={"entity_type": "task", "entity_id": "task-b", "body": "peek"}, headers=headers_a).status_code == 404
    assert client.get("/api/v1/customers/cust-b/workspace", headers=headers_a).status_code == 404
    assert client.post("/api/v1/customers/cust-b/contacts", json={"name": "Spy"}, headers=headers_a).status_code == 404
    assert client.post("/api/v1/customers/cust-b/notes", json={"kind": "note", "body": "Spy"}, headers=headers_a).status_code == 404

    # Same-tenant defect -> task conversion works
    conv = client.post("/api/v1/defects/def-a/convert-to-task", headers=headers_a)
    assert conv.status_code == 201
    assert conv.json()["title"].startswith("[QA]")


def test_bootstrap_workspace_for_orphan_auth_user(monkeypatch) -> None:
    configure(monkeypatch)
    # Unauthenticated returns 401
    assert client.post("/api/v1/auth/bootstrap-workspace", json={"company_name": "Nope"}).status_code == 401

    # Existing member returns 409 (cannot hijack/spam companies)
    existing = client.post(
        "/api/v1/auth/bootstrap-workspace",
        json={"company_name": "Dup Corp"},
        headers=auth_headers("owner-1", "owner@a.com", "Olivia Owner"),
    )
    assert existing.status_code == 409

    # Orphan authenticated user gets their own brand-new workspace as owner, NEVER super_admin
    created = client.post(
        "/api/v1/auth/bootstrap-workspace",
        json={"company_name": "Fresh Start Co", "full_name": "Fresh User", "business_model": "corporate_office"},
        headers=auth_headers("orphan-99", "orphan@example.com", "Fresh User"),
    )
    assert created.status_code == 201
    body = created.json()
    assert body["role"] == "owner"
    assert body["is_super_admin"] is False
    assert body["company_name"] == "Fresh Start Co"


