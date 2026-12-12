from datetime import datetime, timezone

from app.models.schemas import Customer, Task


DEMO_CUSTOMERS: tuple[Customer, ...] = (
    Customer(id="cus_001", name="Northstar Labs", status="active", industry="SaaS", health_score=92),
    Customer(id="cus_002", name="Acme Health", status="at_risk", industry="Healthcare", health_score=61),
    Customer(id="cus_003", name="Lumen Retail", status="active", industry="Retail", health_score=84),
)

DEMO_TASKS: tuple[Task, ...] = (
    Task(id="task_001", title="Review Acme Health renewal plan", status="in_progress", priority="high", assignee="Maya Chen", due_at=datetime(2026, 12, 15, 12, tzinfo=timezone.utc)),
    Task(id="task_002", title="Send Northstar Labs QBR recap", status="todo", priority="medium", assignee="Jordan Lee", due_at=datetime(2026, 12, 17, 12, tzinfo=timezone.utc)),
    Task(id="task_003", title="Prepare Lumen Retail adoption report", status="done", priority="low", assignee="Maya Chen", due_at=datetime(2026, 12, 10, 12, tzinfo=timezone.utc)),
)
