from __future__ import annotations

from typing import Any
from urllib.parse import quote

import httpx
from fastapi import HTTPException
from pydantic import SecretStr

from app.core.config import Settings
from app.models.schemas import CalendarEvent, Channel, Customer, Integration, MeResponse, Message, Task, TenantContext, Workspace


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

    def _get(self, table: str, select: str, order: str | None = None, limit: int = 1000, tenant_filter: bool = True) -> list[dict[str, Any]]:
        params: dict[str, str | int] = {
            "select": select,
            "limit": limit,
        }
        if tenant_filter:
            params["tenant_id"] = f"eq.{quote(self.tenant_id, safe='')}"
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

    def workspace(self) -> Workspace:
        rows = self._get("tenants", "id,name,slug", limit=1, tenant_filter=False)
        if not rows:
            raise HTTPException(status_code=404, detail="Workspace was not found")
        return Workspace.model_validate(rows[0])

    def channels(self) -> list[Channel]:
        rows = self._get("channels", "id,name,channel_type,description", order="created_at.asc")
        return [Channel.model_validate(row) for row in rows]

    def messages(self, channel_id: str) -> list[Message]:
        rows = self._get(
            "messages",
            "id,channel_id,sender_id,sender_name,body,created_at",
            order="created_at.asc",
            limit=200,
        )
        return [Message.model_validate(row) for row in rows if str(row.get("channel_id")) == channel_id]

    def calendar_events(self) -> list[CalendarEvent]:
        rows = self._get("calendar_events", "id,title,starts_at,ends_at,location,provider", order="starts_at.asc")
        return [CalendarEvent.model_validate(row) for row in rows]

    def integrations(self) -> list[Integration]:
        rows = self._get("integration_connections", "provider,status,account_label,scopes", order="provider.asc")
        return [Integration.model_validate(row) for row in rows]

    def create_message(self, channel_id: str, sender_id: str, sender_name: str, body: str) -> Message:
        try:
            response = httpx.post(
                f"{self.base_url}/messages",
                headers={**self._headers(), "Content-Type": "application/json", "Prefer": "return=representation"},
                json={"tenant_id": self.tenant_id, "channel_id": channel_id, "sender_id": sender_id, "sender_name": sender_name, "body": body},
                timeout=10.0,
            )
            response.raise_for_status()
            payload = response.json()
        except httpx.HTTPError as exc:
            raise HTTPException(status_code=503, detail="Production database is unavailable") from exc
        if not isinstance(payload, list) or not payload:
            raise HTTPException(status_code=502, detail="Production database returned an invalid response")
        return Message.model_validate(payload[0])
