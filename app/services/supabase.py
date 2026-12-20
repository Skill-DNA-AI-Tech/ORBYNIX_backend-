from __future__ import annotations

from typing import Any
from urllib.parse import quote

import httpx
from fastapi import HTTPException
from pydantic import SecretStr

from app.core.config import Settings
from app.models.schemas import Customer, MeResponse, Task, TenantContext


class SupabaseRepository:
    def __init__(self, settings: Settings) -> None:
        if not settings.supabase_url or not settings.supabase_service_role_key or not settings.tenant_id:
            raise HTTPException(
                status_code=503,
                detail="Production database configuration is missing",
            )
        self.base_url = settings.supabase_url.rstrip("/") + "/rest/v1"
        self.service_role_key: SecretStr = settings.supabase_service_role_key
        self.tenant_id = settings.tenant_id

    def _headers(self) -> dict[str, str]:
        key = self.service_role_key.get_secret_value()
        return {"apikey": key, "Authorization": f"Bearer {key}"}

    def _get(self, table: str, select: str, order: str | None = None, limit: int = 1000) -> list[dict[str, Any]]:
        params: dict[str, str | int] = {
            "select": select,
            "tenant_id": f"eq.{quote(self.tenant_id, safe='')}",
            "limit": limit,
        }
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
        except httpx.HTTPError as exc:
            raise HTTPException(status_code=503, detail="Production database is unavailable") from exc
        if not isinstance(payload, list):
            raise HTTPException(status_code=502, detail="Production database returned an invalid response")
        return payload

    def customers(self) -> list[Customer]:
        rows = self._get("customers", "id,name,status,industry,health_score", order="created_at.asc")
        return [Customer.model_validate(row) for row in rows]

    def tasks(self) -> list[Task]:
        rows = self._get("tasks", "id,title,status,priority,assignee,due_at", order="due_at.asc")
        return [Task.model_validate(row) for row in rows]

    def member(self) -> MeResponse:
        rows = self._get("workspace_members", "user_id,display_name,role", limit=1)
        if not rows:
            raise HTTPException(status_code=404, detail="Workspace member was not found")
        row = rows[0]
        return MeResponse(
            user_id=str(row["user_id"]),
            display_name=str(row["display_name"]),
            role=str(row["role"]),
            tenant=TenantContext(tenant_id=self.tenant_id, is_demo=False, source="supabase"),
        )
