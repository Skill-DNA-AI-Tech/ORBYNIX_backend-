from __future__ import annotations

from typing import Any

BUSINESS_MODELS = (
    "corporate_office",
    "workshop_training",
    "agency_services",
    "retail_inventory",
    "manufacturing",
    "custom",
)

# Default enabled card keys per business model preset
BUSINESS_MODEL_PRESETS: dict[str, set[str]] = {
    "corporate_office": {
        "overview",
        "connect_chat",
        "projects_tasks",
        "defects_qa",
        "workshops",
        "calendar",
        "team_members",
        "reports",
        "settings",
    },
    "workshop_training": {
        "overview",
        "connect_chat",
        "workshops",
        "projects_tasks",
        "calendar",
        "team_members",
        "reports",
        "settings",
    },
    "agency_services": {
        "overview",
        "connect_chat",
        "projects_tasks",
        "defects_qa",
        "customers_crm",
        "calendar",
        "team_members",
        "reports",
        "finance",
        "settings",
    },
    "retail_inventory": {
        "overview",
        "connect_chat",
        "customers_crm",
        "inventory",
        "finance",
        "hr_attendance",
        "calendar",
        "team_members",
        "reports",
        "settings",
    },
    "manufacturing": {
        "overview",
        "connect_chat",
        "projects_tasks",
        "inventory",
        "customers_crm",
        "hr_attendance",
        "finance",
        "calendar",
        "team_members",
        "reports",
        "settings",
    },
    "custom": {
        "overview",
        "settings",
    },
}

# Master catalog fallback for tests & preset application
MODULE_CATALOG_SEED: list[dict[str, Any]] = [
    {"key": "overview", "default_title": "Overview", "description": "Executive KPIs, priority focus, and live workspace health.", "category": "core", "route_web": "/", "route_mobile": "Overview", "sort_order": 10},
    {"key": "connect_chat", "default_title": "Connect Chat", "description": "Slack/Teams-style real-time channels and threaded messaging.", "category": "collaboration", "route_web": "/workspace", "route_mobile": "Workspace", "sort_order": 20},
    {"key": "projects_tasks", "default_title": "Projects & Tasks", "description": "Sprint tasks, ownership, priority tracking, and status updates.", "category": "operations", "route_web": "/tasks", "route_mobile": "Tasks", "sort_order": 30},
    {"key": "defects_qa", "default_title": "Defects & QA", "description": "Corporate bug lifecycle for Developers, Testers, and Managers.", "category": "engineering", "route_web": "/defects", "route_mobile": "Defects", "sort_order": 40},
    {"key": "workshops", "default_title": "Workshops", "description": "Team training sessions, agendas, and knowledge hubs.", "category": "collaboration", "route_web": "/workspace", "route_mobile": "Workspace", "sort_order": 50},
    {"key": "calendar", "default_title": "Calendar", "description": "Shared team schedules, standups, and delivery milestones.", "category": "collaboration", "route_web": "/calendar", "route_mobile": "Calendar", "sort_order": 60},
    {"key": "customers_crm", "default_title": "Customers & CRM", "description": "Accounts, health scores, renewals, and client relationships.", "category": "growth", "route_web": "/customers", "route_mobile": "Customers", "sort_order": 70},
    {"key": "team_members", "default_title": "Team Members", "description": "Company directory, departments, and corporate role assignments.", "category": "admin", "route_web": "/workspace", "route_mobile": "Workspace", "sort_order": 80},
    {"key": "reports", "default_title": "Reports", "description": "Operational metrics, task velocity, and QA summaries.", "category": "insights", "route_web": "/", "route_mobile": "Overview", "sort_order": 90},
    {"key": "settings", "default_title": "Settings", "description": "Workspace preferences, security, and APK updates.", "category": "admin", "route_web": "/settings", "route_mobile": "Settings", "sort_order": 100},
    {"key": "finance", "default_title": "Finance", "description": "Cash flow, invoices, and operational budgets.", "category": "business", "route_web": "/finance", "route_mobile": "Finance", "sort_order": 110},
    {"key": "inventory", "default_title": "Inventory", "description": "Stock levels, suppliers, and fulfillment signals.", "category": "business", "route_web": "/inventory", "route_mobile": "Inventory", "sort_order": 120},
    {"key": "hr_attendance", "default_title": "HR & Attendance", "description": "Staff directory, shifts, and attendance logs.", "category": "business", "route_web": "/employees", "route_mobile": "Employees", "sort_order": 130},
    {"key": "ai_assistant", "default_title": "AI Assistant", "description": "AI co-pilot for summaries, triage, and automation.", "category": "intelligence", "route_web": "/ai-assistant", "route_mobile": "AI Assistant", "sort_order": 140},
]

# Normalize legacy roles gracefully
def normalize_role(role: str) -> str:
    value = (role or "member").strip().lower()
    if value == "admin":
        return "company_admin"
    if value == "viewer":
        return "member"
    return value


# Layer 2 Corporate Role RBAC matrix for card actions
ROLE_PERMISSIONS: dict[str, dict[str, set[str]]] = {
    "owner": {"*": {"view", "create", "edit", "delete"}},
    "company_admin": {"*": {"view", "create", "edit", "delete"}},
    "manager": {
        "*": {"view", "create", "edit"},
        "projects_tasks": {"view", "create", "edit", "delete"},
        "defects_qa": {"view", "create", "edit", "delete"},
        "calendar": {"view", "create", "edit", "delete"},
        "customers_crm": {"view", "create", "edit"},
        "connect_chat": {"view", "create", "edit"},
        "workshops": {"view", "create", "edit"},
        "team_members": {"view"},
        "reports": {"view"},
        "settings": {"view"},
    },
    "developer": {
        "overview": {"view"},
        "connect_chat": {"view", "create"},
        "workshops": {"view"},
        "projects_tasks": {"view", "create", "edit"},
        "defects_qa": {"view", "edit"},
        "calendar": {"view"},
        "customers_crm": {"view"},
        "team_members": {"view"},
        "reports": {"view"},
        "settings": {"view"},
    },
    "tester": {
        "overview": {"view"},
        "connect_chat": {"view", "create"},
        "workshops": {"view"},
        "projects_tasks": {"view"},
        "defects_qa": {"view", "create", "edit"},
        "calendar": {"view"},
        "customers_crm": {"view"},
        "team_members": {"view"},
        "reports": {"view"},
        "settings": {"view"},
    },
    "member": {
        "overview": {"view"},
        "connect_chat": {"view", "create"},
        "workshops": {"view"},
        "projects_tasks": {"view"},
        "defects_qa": {"view"},
        "calendar": {"view"},
        "customers_crm": {"view"},
        "team_members": {"view"},
        "settings": {"view"},
    },
}


def role_allows(role: str, module_key: str, action: str) -> bool:
    norm = normalize_role(role)
    rules = ROLE_PERMISSIONS.get(norm, ROLE_PERMISSIONS["member"])
    if module_key in rules:
        return action in rules[module_key]
    wildcard = rules.get("*", set())
    return action in wildcard


# Valid defect status transitions & which corporate roles may perform them
DEFECT_TRANSITIONS: dict[str, set[str]] = {
    "open": {"assigned", "in_progress", "reopened", "closed"},
    "assigned": {"in_progress", "open", "closed"},
    "in_progress": {"fixed", "assigned", "blocked" if False else "reopened"},
    "fixed": {"retest", "verified", "reopened", "closed"},
    "retest": {"verified", "reopened"},
    "verified": {"closed", "reopened"},
    "closed": {"reopened"},
    "reopened": {"assigned", "in_progress", "fixed"},
}

ROLE_DEFECT_TARGET_STATUSES: dict[str, set[str]] = {
    "owner": {"open", "assigned", "in_progress", "fixed", "retest", "verified", "closed", "reopened"},
    "company_admin": {"open", "assigned", "in_progress", "fixed", "retest", "verified", "closed", "reopened"},
    "manager": {"open", "assigned", "in_progress", "fixed", "retest", "verified", "closed", "reopened"},
    "developer": {"in_progress", "fixed"},
    "tester": {"open", "retest", "verified", "reopened"},
    "member": set(),
}


def can_transition_defect(role: str, current_status: str, target_status: str) -> tuple[bool, str]:
    if current_status == target_status:
        return True, ""
    norm = normalize_role(role)
    allowed_targets = DEFECT_TRANSITIONS.get(current_status, set())
    if target_status not in allowed_targets:
        return False, f"Cannot transition defect from '{current_status}' to '{target_status}'"
    role_targets = ROLE_DEFECT_TARGET_STATUSES.get(norm, set())
    if target_status not in role_targets:
        return False, f"Role '{norm}' is not allowed to set defect status to '{target_status}'"
    return True, ""
