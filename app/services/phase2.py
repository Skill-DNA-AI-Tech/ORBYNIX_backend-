from __future__ import annotations

import secrets
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import quote
from uuid import uuid4

from fastapi import HTTPException

from app.core.config import Settings
from app.services.supabase import SupabaseRepository


class Phase2Service(SupabaseRepository):
    """Unified cross-module service layer for ORBYNIX Phase 2."""

    def __init__(self, settings: Settings, tenant_id: str) -> None:
        super().__init__(settings, tenant_id=tenant_id)

    def ensure_record_in_tenant(self, table: str, record_id: str, label: str = "Record") -> None:
        rows = self._get(
            table,
            "id",
            limit=1,
            filters={"id": f"eq.{quote(record_id, safe='')}"},
        )
        if not rows:
            raise HTTPException(status_code=404, detail=f"{label} was not found")

    # ------------------------------------------------------------------ Settings & Onboarding
    def get_workspace_settings(self) -> dict[str, Any]:
        tid = self._require_tenant()
        company = self.company_by_id(tid) or {}
        rows = self._get(
            "workspace_settings",
            "tenant_id,logo_url,brand_color,timezone,working_hours_json,notification_prefs_json,updated_at",
            limit=1,
            tenant_filter=False,
            filters={"tenant_id": f"eq.{quote(tid, safe='')}"},
        )
        ws = rows[0] if rows else {
            "tenant_id": tid,
            "logo_url": None,
            "brand_color": "#2f80ff",
            "timezone": "UTC",
            "working_hours_json": {"start": "09:00", "end": "18:00", "days": [1, 2, 3, 4, 5]},
            "notification_prefs_json": {"mentions": True, "assignments": True, "status_changes": True, "meetings": True},
        }
        return {
            **ws,
            "company_name": company.get("name", ""),
            "business_model": company.get("business_model", "corporate_office"),
            "status": company.get("status", "active"),
            "max_members": company.get("max_members", 25),
            "onboarding_completed": bool(company.get("onboarding_completed", False)),
            "sample_data_loaded": bool(company.get("sample_data_loaded", False)),
        }

    def update_workspace_settings(self, payload: dict[str, Any], actor_user_id: str) -> dict[str, Any]:
        tid = self._require_tenant()
        if "company_name" in payload and payload["company_name"]:
            self._patch("tenants", {"id": f"eq.{quote(tid, safe='')}"}, {"name": str(payload.pop("company_name")).strip()})
        else:
            payload.pop("company_name", None)
        if "onboarding_completed" in payload:
            self._patch(
                "tenants",
                {"id": f"eq.{quote(tid, safe='')}"},
                {"onboarding_completed": bool(payload.pop("onboarding_completed"))},
            )
        if payload:
            body = {**payload, "tenant_id": tid, "updated_by": actor_user_id, "updated_at": datetime.now(timezone.utc).isoformat()}
            self._post(
                "workspace_settings",
                body,
                prefer="resolution=merge-duplicates,return=representation",
                on_conflict="tenant_id",
            )
        self.write_audit_log(
            actor_user_id=actor_user_id,
            tenant_id=tid,
            action="workspace.settings_updated",
            target_type="workspace_settings",
            target_id=tid,
            after_json=payload,
        )
        return self.get_workspace_settings()

    # ------------------------------------------------------------------ Opt-in Sample Data
    def load_sample_data(self, actor_user_id: str, actor_name: str) -> dict[str, Any]:
        tid = self._require_tenant()
        now = datetime.now(timezone.utc)
        company = self.company_by_id(tid) or {}
        if company.get("sample_data_loaded"):
            return {"loaded": True, "message": "Sample workspace data is already loaded."}

        proj = self._post(
            "projects",
            {
                "tenant_id": tid,
                "name": "ORBYNIX Product Launch",
                "key": f"LAUNCH-{str(uuid4())[:4].upper()}",
                "goal": "Ship v1.0 across Web & Android with zero critical bugs.",
                "status": "active",
                "lead_name": actor_name,
                "is_sample": True,
            },
        )
        cust = self._post(
            "customers",
            {
                "tenant_id": tid,
                "name": f"Sample Account · Northstar ({str(uuid4())[:3].upper()})",
                "industry": "Technology",
                "status": "active",
                "health_score": 88,
                "annual_value": 24000,
                "next_follow_up_at": (now + timedelta(days=3)).isoformat(),
                "is_sample": True,
            },
        )
        ch = self._post(
            "channels",
            {
                "tenant_id": tid,
                "name": f"sample-launch-{str(uuid4())[:3].lower()}",
                "channel_type": "public",
                "description": "Sample linked launch room (opt-in demo data)",
                "project_id": proj["id"],
                "customer_id": cust["id"],
                "meeting_url": f"https://meet.jit.si/orbynix-{str(uuid4())[:8]}",
                "is_sample": True,
            },
        )
        msg = self._post(
            "messages",
            {
                "tenant_id": tid,
                "channel_id": ch["id"],
                "sender_id": actor_user_id,
                "sender_name": actor_name,
                "body": "Welcome! This is opt-in sample data. You can create a task, log a bug, or schedule a call right from any message.",
                "is_sample": True,
            },
        )
        self._post(
            "tasks",
            {
                "tenant_id": tid,
                "title": "Sample: Review onboarding checklist",
                "description": "Walk through the team onboarding flow and confirm permissions.",
                "status": "in_progress",
                "priority": "high",
                "assignee": actor_name,
                "due_at": (now + timedelta(days=2)).isoformat(),
                "project_id": proj["id"],
                "customer_id": cust["id"],
                "channel_id": ch["id"],
                "source_message_id": msg["id"],
                "labels": ["sample", "onboarding"],
                "estimate_hours": 3,
                "is_sample": True,
            },
        )
        self._post(
            "defects",
            {
                "tenant_id": tid,
                "title": "Sample: Verify Android narrow-screen spacing",
                "description": "Check card margins on 360dp width phones.",
                "severity": "medium",
                "status": "open",
                "reporter_id": actor_user_id,
                "reporter_name": actor_name,
                "assignee_name": actor_name,
                "expected_behavior": "All buttons wrap cleanly without horizontal scroll.",
                "actual_behavior": "Sample QA record for testing status workflow.",
                "environment": "Android APK",
                "project_id": proj["id"],
                "customer_id": cust["id"],
                "linked_channel_id": ch["id"],
                "source_message_id": msg["id"],
                "target_date": (now + timedelta(days=4)).isoformat(),
                "is_sample": True,
            },
        )
        self._post(
            "calendar_events",
            {
                "tenant_id": tid,
                "title": "Sample: Weekly Delivery Standup",
                "description": "Quick cross-team sync across web, mobile, and QA.",
                "starts_at": (now + timedelta(hours=2)).isoformat(),
                "ends_at": (now + timedelta(hours=2, minutes=30)).isoformat(),
                "location": "Jitsi Room",
                "meeting_url": f"https://meet.jit.si/orbynix-{str(uuid4())[:8]}",
                "provider": "internal",
                "project_id": proj["id"],
                "customer_id": cust["id"],
                "is_sample": True,
            },
        )
        self._patch("tenants", {"id": f"eq.{quote(tid, safe='')}"}, {"sample_data_loaded": True})
        return {"loaded": True, "message": "Opt-in sample workspace loaded. Clear it anytime from Settings."}

    def clear_sample_data(self) -> dict[str, Any]:
        import httpx

        tid = self._require_tenant()
        for table in ("messages", "tasks", "defects", "calendar_events", "channels", "projects", "customers"):
            try:
                httpx.delete(
                    f"{self.base_url}/{table}",
                    headers=self._headers(),
                    params={"tenant_id": f"eq.{quote(tid, safe='')}", "is_sample": "eq.true"},
                    timeout=10.0,
                )
            except httpx.HTTPError:
                pass
        self._patch("tenants", {"id": f"eq.{quote(tid, safe='')}"}, {"sample_data_loaded": False})
        return {"cleared": True, "message": "All sample records removed."}

    # ------------------------------------------------------------------ Invites (Token Flow)
    def create_invite_token(
        self,
        email: str,
        full_name: str,
        role: str,
        department: str | None,
        invited_by: str,
    ) -> dict[str, Any]:
        token = secrets.token_urlsafe(24)
        expires_at = (datetime.now(timezone.utc) + timedelta(days=7)).isoformat()
        row = self._post(
            "workspace_invites",
            {
                "tenant_id": self._require_tenant(),
                "token": token,
                "email": email.strip().lower(),
                "full_name": full_name.strip(),
                "role": role,
                "department": department.strip() if department else None,
                "invited_by": invited_by,
                "expires_at": expires_at,
            },
        )
        return row

    # ------------------------------------------------------------------ Notifications (Unified Inbox)
    def notify(
        self,
        recipient_user_id: str,
        notif_type: str,
        title: str,
        body: str = "",
        actor_name: str | None = None,
        entity_type: str | None = None,
        entity_id: str | None = None,
        link_web: str = "/",
    ) -> None:
        if not recipient_user_id:
            return
        try:
            self._post(
                "notifications",
                {
                    "tenant_id": self._require_tenant(),
                    "recipient_user_id": recipient_user_id,
                    "actor_name": actor_name,
                    "type": notif_type,
                    "title": title[:200],
                    "body": body[:1000],
                    "entity_type": entity_type,
                    "entity_id": entity_id,
                    "link_web": link_web,
                    "is_read": False,
                },
            )
        except HTTPException:
            pass

    def list_notifications(self, user_id: str, limit: int = 80) -> list[dict[str, Any]]:
        return self._get(
            "notifications",
            "id,type,title,body,actor_name,entity_type,entity_id,link_web,is_read,created_at",
            order="created_at.desc",
            limit=limit,
            filters={"recipient_user_id": f"eq.{quote(user_id, safe='')}"},
        )

    def mark_notification_read(self, notification_id: str, user_id: str) -> dict[str, Any]:
        rows = self._patch(
            "notifications",
            {
                "id": f"eq.{quote(notification_id, safe='')}",
                "tenant_id": f"eq.{quote(self._require_tenant(), safe='')}",
                "recipient_user_id": f"eq.{quote(user_id, safe='')}",
            },
            {"is_read": True},
        )
        if not rows:
            raise HTTPException(status_code=404, detail="Notification not found")
        return rows[0]

    def mark_all_notifications_read(self, user_id: str) -> dict[str, Any]:
        self._patch(
            "notifications",
            {
                "tenant_id": f"eq.{quote(self._require_tenant(), safe='')}",
                "recipient_user_id": f"eq.{quote(user_id, safe='')}",
                "is_read": "eq.false",
            },
            {"is_read": True},
        )
        return {"ok": True}

    # ------------------------------------------------------------------ Global Search (Cmd+K)
    def global_search(self, query: str) -> dict[str, Any]:
        q = query.strip().lower()
        if not q:
            return {"tasks": [], "defects": [], "customers": [], "messages": [], "events": [], "members": []}

        tasks = [
            {"id": r["id"], "title": r["title"], "subtitle": f"{r['status']} · {r['assignee']}", "href": "/tasks"}
            for r in self._get("tasks", "id,title,status,assignee", limit=150)
            if q in str(r.get("title", "")).lower() or q in str(r.get("assignee", "")).lower()
        ][:8]
        defects = [
            {"id": r["id"], "title": r["title"], "subtitle": f"{r['severity']} · {r['status']}", "href": "/defects"}
            for r in self._get("defects", "id,title,severity,status", limit=150)
            if q in str(r.get("title", "")).lower()
        ][:8]
        customers = [
            {"id": r["id"], "title": r["name"], "subtitle": f"{r['industry']} · {r['status']}", "href": "/customers"}
            for r in self._get("customers", "id,name,industry,status", limit=150)
            if q in str(r.get("name", "")).lower() or q in str(r.get("industry", "")).lower()
        ][:8]
        messages = [
            {"id": r["id"], "title": str(r["body"])[:80], "subtitle": r["sender_name"], "href": f"/workspace?channel={r['channel_id']}"}
            for r in self._get("messages", "id,channel_id,sender_name,body", limit=200)
            if q in str(r.get("body", "")).lower() or q in str(r.get("sender_name", "")).lower()
        ][:8]
        events = [
            {"id": r["id"], "title": r["title"], "subtitle": str(r["starts_at"])[:16].replace("T", " "), "href": "/calendar"}
            for r in self._get("calendar_events", "id,title,starts_at", limit=100)
            if q in str(r.get("title", "")).lower()
        ][:6]
        members = [
            {"id": r["user_id"], "title": r.get("full_name") or r["display_name"], "subtitle": f"{r['role']} · {r['email']}", "href": "/team"}
            for r in self._get("workspace_members", "user_id,display_name,full_name,email,role", limit=100)
            if q in str(r.get("full_name") or r.get("display_name") or "").lower() or q in str(r.get("email", "")).lower()
        ][:6]
        return {"tasks": tasks, "defects": defects, "customers": customers, "messages": messages, "events": events, "members": members}

    # ------------------------------------------------------------------ Projects & Sprints
    def list_projects(self) -> list[dict[str, Any]]:
        return self._get("projects", "*", order="created_at.desc")

    def create_project(self, payload: dict[str, Any]) -> dict[str, Any]:
        return self._post("projects", {**payload, "tenant_id": self._require_tenant()})

    def update_project(self, project_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        return self._patch_tenant_record("projects", project_id, payload)

    def delete_project(self, project_id: str) -> None:
        self._delete_tenant_record("projects", project_id)

    def list_sprints(self, project_id: str | None = None) -> list[dict[str, Any]]:
        filters = {"project_id": f"eq.{quote(project_id, safe='')}"} if project_id else None
        return self._get("sprints", "*", order="created_at.desc", filters=filters)

    def create_sprint(self, payload: dict[str, Any]) -> dict[str, Any]:
        self.ensure_record_in_tenant("projects", str(payload["project_id"]), "Project")
        return self._post("sprints", {**payload, "tenant_id": self._require_tenant()})

    # ------------------------------------------------------------------ Subtasks & Comments
    def list_subtasks(self, task_id: str) -> list[dict[str, Any]]:
        return self._get(
            "task_subtasks",
            "id,task_id,title,is_done,sort_order",
            order="sort_order.asc",
            filters={"task_id": f"eq.{quote(task_id, safe='')}"},
        )

    def create_subtask(self, task_id: str, title: str) -> dict[str, Any]:
        self.ensure_record_in_tenant("tasks", task_id, "Task")
        return self._post(
            "task_subtasks",
            {"tenant_id": self._require_tenant(), "task_id": task_id, "title": title.strip(), "is_done": False},
        )

    def update_subtask(self, subtask_id: str, is_done: bool | None = None, title: str | None = None) -> dict[str, Any]:
        updates: dict[str, Any] = {}
        if is_done is not None:
            updates["is_done"] = is_done
        if title is not None:
            updates["title"] = title.strip()
        return self._patch_tenant_record("task_subtasks", subtask_id, updates)

    def delete_subtask(self, subtask_id: str) -> None:
        self._delete_tenant_record("task_subtasks", subtask_id)

    def list_comments(self, entity_type: str, entity_id: str) -> list[dict[str, Any]]:
        return self._get(
            "comments",
            "id,entity_type,entity_id,author_id,author_name,body,mentions_json,created_at",
            order="created_at.asc",
            filters={
                "entity_type": f"eq.{quote(entity_type, safe='')}",
                "entity_id": f"eq.{quote(entity_id, safe='')}",
            },
        )

    def create_comment(self, entity_type: str, entity_id: str, author_id: str, author_name: str, body: str) -> dict[str, Any]:
        table_map = {
            "task": ("tasks", "Task"),
            "defect": ("defects", "Defect"),
            "customer": ("customers", "Customer"),
            "event": ("calendar_events", "Event"),
            "project": ("projects", "Project"),
        }
        if entity_type in table_map:
            self.ensure_record_in_tenant(table_map[entity_type][0], entity_id, table_map[entity_type][1])
        row = self._post(
            "comments",
            {
                "tenant_id": self._require_tenant(),
                "entity_type": entity_type,
                "entity_id": entity_id,
                "author_id": author_id,
                "author_name": author_name,
                "body": body.strip(),
            },
        )
        # Send @mention notifications by matching member email/name prefix
        if "@" in body:
            for member in self.members():
                handle = member.display_name.split()[0].lower()
                if f"@{handle}" in body.lower() and member.user_id != author_id:
                    self.notify(
                        recipient_user_id=member.user_id,
                        notif_type="mention",
                        title=f"{author_name} mentioned you on a {entity_type}",
                        body=body[:240],
                        actor_name=author_name,
                        entity_type=entity_type,
                        entity_id=entity_id,
                        link_web={"task": "/tasks", "defect": "/defects", "customer": "/customers", "event": "/calendar"}.get(entity_type, "/"),
                    )
        return row

    # ------------------------------------------------------------------ Chat Enhancements
    def update_message(self, message_id: str, updates: dict[str, Any]) -> dict[str, Any]:
        if "body" in updates:
            updates["edited_at"] = datetime.now(timezone.utc).isoformat()
        return self._patch_tenant_record("messages", message_id, updates)

    def delete_message(self, message_id: str) -> dict[str, Any]:
        return self._patch_tenant_record("messages", message_id, {"is_deleted": True, "body": "[Message deleted]"})

    def toggle_reaction(self, message_id: str, user_id: str, emoji: str) -> dict[str, Any]:
        import httpx

        self.ensure_record_in_tenant("messages", message_id, "Message")
        existing = self._get(
            "message_reactions",
            "message_id,user_id,emoji",
            filters={
                "message_id": f"eq.{quote(message_id, safe='')}",
                "user_id": f"eq.{quote(user_id, safe='')}",
                "emoji": f"eq.{quote(emoji, safe='')}",
            },
        )
        if existing:
            httpx.delete(
                f"{self.base_url}/message_reactions",
                headers=self._headers(),
                params={
                    "tenant_id": f"eq.{quote(self._require_tenant(), safe='')}",
                    "message_id": f"eq.{quote(message_id, safe='')}",
                    "user_id": f"eq.{quote(user_id, safe='')}",
                    "emoji": f"eq.{quote(emoji, safe='')}",
                },
                timeout=10.0,
            )
            return {"active": False, "emoji": emoji}
        self._post(
            "message_reactions",
            {
                "tenant_id": self._require_tenant(),
                "message_id": message_id,
                "user_id": user_id,
                "emoji": emoji,
            },
        )
        return {"active": True, "emoji": emoji}

    def list_reactions(self, channel_id: str) -> dict[str, list[dict[str, Any]]]:
        msgs = self._get("messages", "id", filters={"channel_id": f"eq.{quote(channel_id, safe='')}"}, limit=200)
        msg_ids = {m["id"] for m in msgs}
        if not msg_ids:
            return {}
        reactions = self._get("message_reactions", "message_id,user_id,emoji", limit=1000)
        grouped: dict[str, list[dict[str, Any]]] = {}
        for r in reactions:
            mid = r["message_id"]
            if mid in msg_ids:
                grouped.setdefault(mid, []).append(r)
        return grouped

    # ------------------------------------------------------------------ Calendar Feed & RSVP & .ics
    def calendar_feed(self) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        for ev in self._get("calendar_events", "*", order="starts_at.asc"):
            items.append({
                "id": ev["id"],
                "layer": "event",
                "title": ev["title"],
                "starts_at": ev["starts_at"],
                "ends_at": ev["ends_at"],
                "location": ev.get("location"),
                "meeting_url": ev.get("meeting_url"),
                "href": "/calendar",
            })
        for t in self._get("tasks", "id,title,status,priority,due_at", limit=300):
            if t.get("due_at") and t.get("status") != "done":
                items.append({
                    "id": f"task-{t['id']}",
                    "layer": "task",
                    "title": f"Task due: {t['title']}",
                    "starts_at": t["due_at"],
                    "ends_at": t["due_at"],
                    "priority": t.get("priority"),
                    "href": "/tasks",
                })
        for d in self._get("defects", "id,title,severity,status,target_date", limit=300):
            if d.get("target_date") and d.get("status") not in ("verified", "closed"):
                items.append({
                    "id": f"defect-{d['id']}",
                    "layer": "defect",
                    "title": f"QA target: {d['title']}",
                    "starts_at": d["target_date"],
                    "ends_at": d["target_date"],
                    "severity": d.get("severity"),
                    "href": "/defects",
                })
        for c in self._get("customers", "id,name,status,next_follow_up_at", limit=300):
            if c.get("next_follow_up_at"):
                items.append({
                    "id": f"crm-{c['id']}",
                    "layer": "crm",
                    "title": f"Follow-up: {c['name']}",
                    "starts_at": c["next_follow_up_at"],
                    "ends_at": c["next_follow_up_at"],
                    "href": "/customers",
                })
        items.sort(key=lambda x: str(x["starts_at"]))
        return items

    def rsvp_event(self, event_id: str, user_id: str, member_name: str, status: str) -> dict[str, Any]:
        self.ensure_record_in_tenant("calendar_events", event_id, "Event")
        return self._post(
            "event_attendees",
            {
                "event_id": event_id,
                "tenant_id": self._require_tenant(),
                "member_user_id": user_id,
                "member_name": member_name,
                "rsvp_status": status,
                "updated_at": datetime.now(timezone.utc).isoformat(),
            },
            prefer="resolution=merge-duplicates,return=representation",
            on_conflict="event_id,member_user_id",
        )

    def export_ics(self) -> str:
        lines = [
            "BEGIN:VCALENDAR",
            "VERSION:2.0",
            "PRODID:-//ORBYNIX//Shared Calendar//EN",
        ]
        for ev in self._get("calendar_events", "id,title,starts_at,ends_at,location,meeting_url,description", order="starts_at.asc"):
            start = str(ev["starts_at"]).replace("-", "").replace(":", "").replace("+00:00", "Z").split(".")[0]
            if not start.endswith("Z"):
                start += "Z"
            end = str(ev["ends_at"]).replace("-", "").replace(":", "").replace("+00:00", "Z").split(".")[0]
            if not end.endswith("Z"):
                end += "Z"
            lines.extend([
                "BEGIN:VEVENT",
                f"UID:{ev['id']}@orbynix",
                f"SUMMARY:{str(ev['title']).replace(',', ' ')}",
                f"DTSTART:{start}",
                f"DTEND:{end}",
                f"LOCATION:{ev.get('meeting_url') or ev.get('location') or 'ORBYNIX'}",
                f"DESCRIPTION:{str(ev.get('description') or '').replace(chr(10), ' ')}",
                "END:VEVENT",
            ])
        lines.append("END:VCALENDAR")
        return "\r\n".join(lines) + "\r\n"

    # ------------------------------------------------------------------ CRM Contacts, Notes & Health Score
    def customer_workspace(self, customer_id: str) -> dict[str, Any]:
        contacts = self._get("customer_contacts", "*", filters={"customer_id": f"eq.{quote(customer_id, safe='')}"})
        notes = self._get("customer_notes", "*", order="created_at.desc", filters={"customer_id": f"eq.{quote(customer_id, safe='')}"})
        tasks = self._get("tasks", "id,title,status,priority,assignee,due_at", filters={"customer_id": f"eq.{quote(customer_id, safe='')}"})
        defects = self._get("defects", "id,title,severity,status,assignee_name", filters={"customer_id": f"eq.{quote(customer_id, safe='')}"})
        events = self._get("calendar_events", "id,title,starts_at,meeting_url", filters={"customer_id": f"eq.{quote(customer_id, safe='')}"})

        # Rule-driven health score (starts at 100, penalizes open defects & overdue tasks, rewards recent engagement)
        score = 90
        critical_open = sum(1 for d in defects if d.get("status") not in ("verified", "closed") and d.get("severity") in ("high", "critical"))
        now = datetime.now(timezone.utc)
        overdue_tasks = 0
        for t in tasks:
            if t.get("status") != "done" and t.get("due_at"):
                try:
                    if datetime.fromisoformat(str(t["due_at"]).replace("Z", "+00:00")) < now:
                        overdue_tasks += 1
                except ValueError:
                    pass
        score -= critical_open * 15
        score -= overdue_tasks * 10
        score += min(10, len(notes) * 3)
        score = max(10, min(100, score))

        return {
            "contacts": contacts,
            "notes": notes,
            "tasks": tasks,
            "defects": defects,
            "events": events,
            "computed_health_score": score,
            "health_factors": {
                "open_high_defects": critical_open,
                "overdue_tasks": overdue_tasks,
                "recent_notes": len(notes),
            },
        }

    # ------------------------------------------------------------------ Defect -> Task conversion
    def convert_defect_to_task(self, defect_id: str, actor_user_id: str, actor_name: str) -> dict[str, Any]:
        defect = self.defect_by_id(defect_id)
        if not defect:
            raise HTTPException(status_code=404, detail="Defect was not found")
        priority = "urgent" if defect.severity == "critical" else "high" if defect.severity == "high" else "medium"
        task = self._post(
            "tasks",
            {
                "tenant_id": self._require_tenant(),
                "title": f"[QA] {defect.title}",
                "description": f"{defect.description}\n\nRepro: {defect.repro_steps or 'N/A'}".strip(),
                "status": "todo",
                "priority": priority,
                "assignee": defect.assignee_name or actor_name,
                "due_at": (datetime.now(timezone.utc) + timedelta(days=2)).isoformat(),
                "labels": ["qa-defect"],
            },
        )
        self._patch_tenant_record("defects", defect_id, {"linked_task_id": task["id"]})
        self.create_comment("defect", defect_id, actor_user_id, actor_name, f"Converted to linked task: {task['title']}")
        return task

    # ------------------------------------------------------------------ Actionable Overview KPIs
    def actionable_overview(self, user_id: str, display_name: str) -> dict[str, Any]:
        now = datetime.now(timezone.utc)
        today_str = now.date().isoformat()
        tasks = self._get("tasks", "id,title,status,priority,assignee,due_at", limit=500)
        defects = self._get("defects", "id,title,severity,status,assignee_name", limit=500)
        events = self._get("calendar_events", "id,title,starts_at,meeting_url", order="starts_at.asc", limit=200)
        customers = self._get("customers", "id,status", limit=500)
        notifs = self.list_notifications(user_id, limit=100)

        my_open_tasks = [t for t in tasks if t.get("status") != "done" and display_name.lower() in str(t.get("assignee", "")).lower()]
        overdue_tasks = []
        for t in tasks:
            if t.get("status") != "done" and t.get("due_at"):
                try:
                    if datetime.fromisoformat(str(t["due_at"]).replace("Z", "+00:00")) < now:
                        overdue_tasks.append(t)
                except ValueError:
                    pass
        active_defects = [d for d in defects if d.get("status") not in ("verified", "closed")]
        todays_meetings = [e for e in events if str(e.get("starts_at", "")).startswith(today_str)]
        unread_mentions = sum(1 for n in notifs if not n.get("is_read"))

        focus_items: list[dict[str, str]] = []
        for t in (overdue_tasks + my_open_tasks)[:4]:
            focus_items.append({
                "id": f"task-{t['id']}",
                "kind": "task",
                "title": str(t["title"]),
                "subtitle": f"{t['priority']} · {t['status']} · {t['assignee']}",
                "href": "/tasks",
            })
        for d in active_defects[:3]:
            focus_items.append({
                "id": f"defect-{d['id']}",
                "kind": "defect",
                "title": str(d["title"]),
                "subtitle": f"{d['severity']} · {d['status']}",
                "href": "/defects",
            })
        for e in todays_meetings[:2]:
            focus_items.append({
                "id": f"event-{e['id']}",
                "kind": "event",
                "title": str(e["title"]),
                "subtitle": f"Today {str(e['starts_at'])[11:16]}",
                "href": "/calendar",
            })

        return {
            "metrics": {
                "customers": len(customers),
                "active_customers": sum(1 for c in customers if c.get("status") == "active"),
                "at_risk_customers": sum(1 for c in customers if c.get("status") == "at_risk"),
                "open_tasks": sum(1 for t in tasks if t.get("status") != "done"),
                "my_open_tasks": len(my_open_tasks),
                "overdue_items": len(overdue_tasks),
                "active_defects": len(active_defects),
                "todays_meetings": len(todays_meetings),
                "unread_notifications": unread_mentions,
            },
            "focus": [item["title"] for item in focus_items[:5]],
            "focus_items": focus_items[:8],
        }
