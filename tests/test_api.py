from datetime import datetime, timezone

from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.main import app
from app.models.schemas import Customer, MeResponse, Task, TenantContext


client = TestClient(app)


class FakeRepository:
    def __init__(self, settings) -> None:
        assert settings.tenant_id == "production-tenant"

    def customers(self) -> list[Customer]:
        return [
            Customer(id="customer-1", name="Northstar Labs", status="active", industry="Technology", health_score=92),
            Customer(id="customer-2", name="Acme Health", status="at_risk", industry="Healthcare", health_score=61),
        ]

    def tasks(self) -> list[Task]:
        return [
            Task(
                id="task-1",
                title="Protect the Acme Health renewal",
                status="todo",
                priority="urgent",
                assignee="Alex Morgan",
                due_at=datetime(2026, 12, 23, 14, tzinfo=timezone.utc),
            ),
            Task(
                id="task-2",
                title="Complete the Northstar Labs QBR follow-up",
                status="done",
                priority="high",
                assignee="Jamie Davis",
                due_at=datetime(2026, 12, 22, 9, tzinfo=timezone.utc),
            ),
        ]

    def member(self) -> MeResponse:
        return MeResponse(
            user_id="orbynix-owner",
            display_name="Alex Morgan",
            role="owner",
            tenant=TenantContext(tenant_id="production-tenant", is_demo=False, source="supabase"),
        )


def configure_production_test(monkeypatch, fake_repository: bool = True) -> None:
    monkeypatch.setenv("ORBYNIX_TENANT_ID", "production-tenant")
    monkeypatch.setenv("ORBYNIX_SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setenv("ORBYNIX_SUPABASE_SERVICE_ROLE_KEY", "test-service-role-key")
    get_settings.cache_clear()
    if fake_repository:
        monkeypatch.setattr("app.services.dashboard.SupabaseRepository", FakeRepository)


def test_health_returns_ok_and_request_id() -> None:
    response = client.get("/health", headers={"X-Request-ID": "test-request-123"})
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "orbynix-backend", "version": "0.1.0"}
    assert response.headers["X-Request-ID"] == "test-request-123"


def test_overview_returns_live_repository_metrics(monkeypatch) -> None:
    configure_production_test(monkeypatch)
    response = client.get("/api/v1/overview")
    assert response.status_code == 200
    payload = response.json()
    assert payload["tenant"] == {"tenant_id": "production-tenant", "is_demo": False, "source": "supabase"}
    assert payload["metrics"] == {"customers": 2, "active_customers": 1, "open_tasks": 1, "at_risk_customers": 1}


def test_client_tenant_header_is_not_trusted(monkeypatch) -> None:
    configure_production_test(monkeypatch)
    response = client.get("/api/v1/customers?tenant_id=attacker-tenant", headers={"X-Tenant-ID": "attacker-tenant"})
    assert response.status_code == 200
    assert response.json()["tenant"]["tenant_id"] == "production-tenant"


def test_missing_production_configuration_is_rejected(monkeypatch) -> None:
    monkeypatch.delenv("ORBYNIX_TENANT_ID", raising=False)
    monkeypatch.delenv("ORBYNIX_SUPABASE_URL", raising=False)
    monkeypatch.delenv("ORBYNIX_SUPABASE_SERVICE_ROLE_KEY", raising=False)
    get_settings.cache_clear()
    response = client.get("/api/v1/overview")
    assert response.status_code == 503
