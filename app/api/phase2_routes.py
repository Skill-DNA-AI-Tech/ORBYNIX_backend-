from __future__ import annotations

from typing import Any
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field

from app.core.auth import AuthPrincipal, CurrentUser, require_card_access
from app.core.config import Settings, get_settings
from app.services.phase2 import Phase2Service

router = APIRouter(prefix="/api/v1")
SettingsDependency = Depends(get_settings)


class SettingsUpdatePayload(BaseModel):
    company_name: str | None = Field(default=None, max_length=160)
    logo_url: str | None = Field(default=None, max_length=500)
    brand_color: str | None = Field(default=None, max_length=20)
    timezone: str | None = Field(default=None, max_length=80)
    working_hours_json: dict[str, Any] | None = None
    notification_prefs_json: dict[str, Any] | None = None
    onboarding_completed: bool | None = None


class ProjectPayload(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    key: str = Field(min_length=2, max_length=16)
    goal: str | None = Field(default=None, max_length=500)
    status: str = Field(default="active", pattern="^(active|planned|completed|archived)$")
    customer_id: str | None = None
    channel_id: str | None = None
    lead_name: str | None = None


class SprintPayload(BaseModel):
    project_id: str
    name: str = Field(min_length=1, max_length=120)
    goal: str | None = Field(default=None, max_length=500)
    starts_at: str | None = None
    ends_at: str | None = None
    status: str = Field(default="planned", pattern="^(planned|active|completed)$")


class SubtaskPayload(BaseModel):
    title: str = Field(min_length=1, max_length=240)


class SubtaskPatch(BaseModel):
    title: str | None = None
    is_done: bool | None = None


class CommentPayload(BaseModel):
    entity_type: str = Field(pattern="^(task|defect|customer|event|project)$")
    entity_id: str
    body: str = Field(min_length=1, max_length=4000)


class MessagePatch(BaseModel):
    body: str | None = Field(default=None, min_length=1, max_length=4000)
    is_pinned: bool | None = None


class ReactionPayload(BaseModel):
    emoji: str = Field(min_length=1, max_length=16)


class RsvpPayload(BaseModel):
    rsvp_status: str = Field(pattern="^(pending|going|maybe|declined)$")


class ContactPayload(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    email: str | None = None
    phone: str | None = None
    title: str | None = None
    is_primary: bool = False


class CustomerNotePayload(BaseModel):
    kind: str = Field(default="note", pattern="^(note|call|email|meeting)$")
    body: str = Field(min_length=1, max_length=4000)


def _svc(user: AuthPrincipal, settings: Settings) -> Phase2Service:
    if not user.tenant_id:
        raise HTTPException(status_code=403, detail="No active company selected")
    return Phase2Service(settings, tenant_id=user.tenant_id)


# ------------------------------------------------------------------ Actionable Overview & Search
@router.get("/overview/actionable")
def actionable_overview(user: CurrentUser, settings: Settings = SettingsDependency) -> dict[str, Any]:
    return _svc(user, settings).actionable_overview(user.user_id, user.display_name)


@router.get("/search")
def global_search(
    user: CurrentUser,
    q: str = Query(default="", max_length=120),
    settings: Settings = SettingsDependency,
) -> dict[str, Any]:
    return _svc(user, settings).global_search(q)


# ------------------------------------------------------------------ Workspace Settings & Opt-in Sample Data
@router.get("/workspace/settings")
def get_workspace_settings(user: CurrentUser, settings: Settings = SettingsDependency) -> dict[str, Any]:
    return _svc(user, settings).get_workspace_settings()


@router.patch("/workspace/settings")
def patch_workspace_settings(
    payload: SettingsUpdatePayload,
    user: AuthPrincipal = Depends(require_card_access("settings", "edit")),
    settings: Settings = SettingsDependency,
) -> dict[str, Any]:
    return _svc(user, settings).update_workspace_settings(
        payload.model_dump(exclude_unset=True),
        actor_user_id=user.user_id,
    )


@router.post("/workspace/sample-data")
def load_sample_data(
    user: AuthPrincipal = Depends(require_card_access("settings", "edit")),
    settings: Settings = SettingsDependency,
) -> dict[str, Any]:
    return _svc(user, settings).load_sample_data(user.user_id, user.display_name)


@router.delete("/workspace/sample-data")
def clear_sample_data(
    user: AuthPrincipal = Depends(require_card_access("settings", "edit")),
    settings: Settings = SettingsDependency,
) -> dict[str, Any]:
    return _svc(user, settings).clear_sample_data()


# ------------------------------------------------------------------ Unified Inbox / Notifications
@router.get("/notifications")
def list_notifications(user: CurrentUser, settings: Settings = SettingsDependency) -> dict[str, Any]:
    items = _svc(user, settings).list_notifications(user.user_id)
    unread = sum(1 for item in items if not item.get("is_read"))
    return {"items": items, "count": len(items), "unread_count": unread}


@router.post("/notifications/{notification_id}/read")
def read_notification(
    notification_id: str,
    user: CurrentUser,
    settings: Settings = SettingsDependency,
) -> dict[str, Any]:
    return _svc(user, settings).mark_notification_read(notification_id, user.user_id)


@router.post("/notifications/read-all")
def read_all_notifications(user: CurrentUser, settings: Settings = SettingsDependency) -> dict[str, Any]:
    return _svc(user, settings).mark_all_notifications_read(user.user_id)


# ------------------------------------------------------------------ Projects & Sprints
@router.get("/projects")
def list_projects(
    user: AuthPrincipal = Depends(require_card_access("projects_tasks", "view")),
    settings: Settings = SettingsDependency,
) -> dict[str, Any]:
    items = _svc(user, settings).list_projects()
    return {"items": items, "count": len(items)}


@router.post("/projects", status_code=201)
def create_project(
    payload: ProjectPayload,
    user: AuthPrincipal = Depends(require_card_access("projects_tasks", "create")),
    settings: Settings = SettingsDependency,
) -> dict[str, Any]:
    body = payload.model_dump()
    body["key"] = body["key"].strip().upper()
    return _svc(user, settings).create_project(body)


@router.delete("/projects/{project_id}", status_code=204)
def delete_project(
    project_id: str,
    user: AuthPrincipal = Depends(require_card_access("projects_tasks", "delete")),
    settings: Settings = SettingsDependency,
) -> Response:
    _svc(user, settings).delete_project(project_id)
    return Response(status_code=204)


@router.get("/sprints")
def list_sprints(
    project_id: str | None = Query(default=None),
    user: AuthPrincipal = Depends(require_card_access("projects_tasks", "view")),
    settings: Settings = SettingsDependency,
) -> dict[str, Any]:
    items = _svc(user, settings).list_sprints(project_id)
    return {"items": items, "count": len(items)}


@router.post("/sprints", status_code=201)
def create_sprint(
    payload: SprintPayload,
    user: AuthPrincipal = Depends(require_card_access("projects_tasks", "create")),
    settings: Settings = SettingsDependency,
) -> dict[str, Any]:
    return _svc(user, settings).create_sprint(payload.model_dump())


# ------------------------------------------------------------------ Subtasks & Comments
@router.get("/tasks/{task_id}/subtasks")
def get_subtasks(
    task_id: str,
    user: AuthPrincipal = Depends(require_card_access("projects_tasks", "view")),
    settings: Settings = SettingsDependency,
) -> dict[str, Any]:
    items = _svc(user, settings).list_subtasks(task_id)
    return {"items": items, "count": len(items)}


@router.post("/tasks/{task_id}/subtasks", status_code=201)
def add_subtask(
    task_id: str,
    payload: SubtaskPayload,
    user: AuthPrincipal = Depends(require_card_access("projects_tasks", "edit")),
    settings: Settings = SettingsDependency,
) -> dict[str, Any]:
    return _svc(user, settings).create_subtask(task_id, payload.title)


@router.patch("/subtasks/{subtask_id}")
def patch_subtask(
    subtask_id: str,
    payload: SubtaskPatch,
    user: AuthPrincipal = Depends(require_card_access("projects_tasks", "edit")),
    settings: Settings = SettingsDependency,
) -> dict[str, Any]:
    return _svc(user, settings).update_subtask(subtask_id, payload.is_done, payload.title)


@router.delete("/subtasks/{subtask_id}", status_code=204)
def remove_subtask(
    subtask_id: str,
    user: AuthPrincipal = Depends(require_card_access("projects_tasks", "edit")),
    settings: Settings = SettingsDependency,
) -> Response:
    _svc(user, settings).delete_subtask(subtask_id)
    return Response(status_code=204)


@router.get("/comments")
def list_comments(
    user: CurrentUser,
    entity_type: str = Query(...),
    entity_id: str = Query(...),
    settings: Settings = SettingsDependency,
) -> dict[str, Any]:
    items = _svc(user, settings).list_comments(entity_type, entity_id)
    return {"items": items, "count": len(items)}


@router.post("/comments", status_code=201)
def add_comment(
    payload: CommentPayload,
    user: CurrentUser,
    settings: Settings = SettingsDependency,
) -> dict[str, Any]:
    return _svc(user, settings).create_comment(
        payload.entity_type,
        payload.entity_id,
        user.user_id,
        user.display_name,
        payload.body,
    )


# ------------------------------------------------------------------ Chat Enhancements & Meeting Room
@router.patch("/messages/{message_id}")
def patch_message(
    message_id: str,
    payload: MessagePatch,
    user: AuthPrincipal = Depends(require_card_access("connect_chat", "create")),
    settings: Settings = SettingsDependency,
) -> dict[str, Any]:
    return _svc(user, settings).update_message(message_id, payload.model_dump(exclude_unset=True))


@router.delete("/messages/{message_id}")
def remove_message(
    message_id: str,
    user: AuthPrincipal = Depends(require_card_access("connect_chat", "create")),
    settings: Settings = SettingsDependency,
) -> dict[str, Any]:
    return _svc(user, settings).delete_message(message_id)


@router.post("/messages/{message_id}/reactions")
def toggle_reaction(
    message_id: str,
    payload: ReactionPayload,
    user: AuthPrincipal = Depends(require_card_access("connect_chat", "create")),
    settings: Settings = SettingsDependency,
) -> dict[str, Any]:
    return _svc(user, settings).toggle_reaction(message_id, user.user_id, payload.emoji)


@router.get("/channels/{channel_id}/reactions")
def get_reactions(
    channel_id: str,
    user: AuthPrincipal = Depends(require_card_access("connect_chat", "view")),
    settings: Settings = SettingsDependency,
) -> dict[str, Any]:
    return {"reactions": _svc(user, settings).list_reactions(channel_id)}


@router.post("/meetings/instant")
def create_instant_meeting(user: CurrentUser) -> dict[str, str]:
    room = f"orbynix-{str(uuid4())[:12]}"
    return {"room": room, "meeting_url": f"https://meet.jit.si/{room}"}


# ------------------------------------------------------------------ Calendar Feed, RSVP & .ics Export
@router.get("/calendar/feed")
def get_calendar_feed(
    user: AuthPrincipal = Depends(require_card_access("calendar", "view")),
    settings: Settings = SettingsDependency,
) -> dict[str, Any]:
    items = _svc(user, settings).calendar_feed()
    return {"items": items, "count": len(items)}


@router.post("/calendar/events/{event_id}/rsvp")
def rsvp_calendar_event(
    event_id: str,
    payload: RsvpPayload,
    user: AuthPrincipal = Depends(require_card_access("calendar", "view")),
    settings: Settings = SettingsDependency,
) -> dict[str, Any]:
    return _svc(user, settings).rsvp_event(event_id, user.user_id, user.display_name, payload.rsvp_status)


@router.get("/calendar/export.ics", response_class=PlainTextResponse)
def export_calendar_ics(
    user: AuthPrincipal = Depends(require_card_access("calendar", "view")),
    settings: Settings = SettingsDependency,
) -> PlainTextResponse:
    ics = _svc(user, settings).export_ics()
    return PlainTextResponse(
        content=ics,
        media_type="text/calendar",
        headers={"Content-Disposition": 'attachment; filename="orbynix-calendar.ics"'},
    )


# ------------------------------------------------------------------ CRM Workspace & Contacts/Notes
@router.get("/customers/{customer_id}/workspace")
def get_customer_workspace(
    customer_id: str,
    user: AuthPrincipal = Depends(require_card_access("customers_crm", "view")),
    settings: Settings = SettingsDependency,
) -> dict[str, Any]:
    return _svc(user, settings).customer_workspace(customer_id)


@router.post("/customers/{customer_id}/contacts", status_code=201)
def add_customer_contact(
    customer_id: str,
    payload: ContactPayload,
    user: AuthPrincipal = Depends(require_card_access("customers_crm", "edit")),
    settings: Settings = SettingsDependency,
) -> dict[str, Any]:
    svc = _svc(user, settings)
    svc.ensure_record_in_tenant("customers", customer_id, "Customer")
    return svc._post("customer_contacts", {**payload.model_dump(), "tenant_id": user.tenant_id, "customer_id": customer_id})


@router.post("/customers/{customer_id}/notes", status_code=201)
def add_customer_note(
    customer_id: str,
    payload: CustomerNotePayload,
    user: AuthPrincipal = Depends(require_card_access("customers_crm", "edit")),
    settings: Settings = SettingsDependency,
) -> dict[str, Any]:
    svc = _svc(user, settings)
    svc.ensure_record_in_tenant("customers", customer_id, "Customer")
    return svc._post(
        "customer_notes",
        {
            **payload.model_dump(),
            "tenant_id": user.tenant_id,
            "customer_id": customer_id,
            "author_id": user.user_id,
            "author_name": user.display_name,
        },
    )


# ------------------------------------------------------------------ Defects <-> Tasks Conversion
@router.post("/defects/{defect_id}/convert-to-task", status_code=201)
def convert_defect_to_task(
    defect_id: str,
    user: AuthPrincipal = Depends(require_card_access("defects_qa", "edit")),
    settings: Settings = SettingsDependency,
) -> dict[str, Any]:
    return _svc(user, settings).convert_defect_to_task(defect_id, user.user_id, user.display_name)
