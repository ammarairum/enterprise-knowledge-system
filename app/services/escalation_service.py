import json
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

ESCALATIONS_PATH = Path("data/escalations.json")


def create_escalation_ticket(
    question: str,
    reason: str,
    confidence: float,
    candidate_sources: list[dict] | None = None,
) -> dict:
    ESCALATIONS_PATH.parent.mkdir(parents=True, exist_ok=True)

    if ESCALATIONS_PATH.exists():
        tickets = json.loads(ESCALATIONS_PATH.read_text(encoding="utf-8"))
    else:
        tickets = []

    ticket = {
        "ticket_id": f"ESC-{uuid4().hex[:8].upper()}",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "status": "open",
        "queue": "people_operations_review",
        "question": question,
        "reason": reason,
        "confidence": confidence,
        "candidate_sources": candidate_sources or [],
    }

    tickets.append(ticket)
    ESCALATIONS_PATH.write_text(json.dumps(tickets, indent=2), encoding="utf-8")
    return ticket

def list_escalation_tickets(status: str | None = None) -> list[dict]:
    if not ESCALATIONS_PATH.exists():
        return []

    tickets = json.loads(ESCALATIONS_PATH.read_text(encoding="utf-8"))
    if status:
        return [ticket for ticket in tickets if ticket.get("status") == status]

    return tickets