import json
import sys
from pathlib import Path

from fastapi.testclient import TestClient

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import app.main as main_module
from app.services import escalation_service

client = TestClient(main_module.app)


def test_health_check():
    response = client.get("/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "healthy"
    assert body["service"] == "enterprise-knowledge-api"


def test_get_escalations_schema_and_filter(tmp_path, monkeypatch):
    temp_escalations = tmp_path / "escalations.json"
    sample_tickets = [
        {
            "ticket_id": "ESC-00000001",
            "status": "open",
            "queue": "people_operations_review",
            "question": "Sample open question?",
            "reason": "insufficient_context_or_missing_sources",
            "confidence": 0.2,
            "candidate_sources": [],
        },
        {
            "ticket_id": "ESC-00000002",
            "status": "resolved",
            "queue": "people_operations_review",
            "question": "Sample resolved question?",
            "reason": "insufficient_context_or_missing_sources",
            "confidence": 0.1,
            "candidate_sources": [],
        },
    ]
    temp_escalations.write_text(json.dumps(sample_tickets), encoding="utf-8")
    monkeypatch.setattr(escalation_service, "ESCALATIONS_PATH", temp_escalations)

    all_resp = client.get("/escalations")
    assert all_resp.status_code == 200
    assert all_resp.json()["count"] == 2

    open_resp = client.get("/escalations", params={"status": "open"})
    assert open_resp.status_code == 200
    open_body = open_resp.json()
    assert open_body["count"] == 1
    assert open_body["tickets"][0]["ticket_id"] == "ESC-00000001"


def test_ingest_rejects_non_pdf_and_empty_file():
    txt_resp = client.post(
        "/ingest",
        files={"file": ("notes.txt", b"hello world", "text/plain")},
    )
    assert txt_resp.status_code == 400

    empty_resp = client.post(
        "/ingest",
        files={"file": ("empty.pdf", b"", "application/pdf")},
    )
    assert empty_resp.status_code == 400


def test_ask_escalation_contract_mocked(monkeypatch):
    def fake_answer_question(question: str) -> dict:
        return {
            "answer": "The available company documents do not contain enough grounded information to answer this question.",
            "sources": [],
            "status": "needs_human_review",
            "confidence": 0.216,
            "needs_human_review": True,
            "escalation_reason": "insufficient_context_or_missing_sources",
            "escalation_ticket_id": "ESC-MOCK1234",
        }

    monkeypatch.setattr(main_module, "answer_question", fake_answer_question)

    response = client.post("/ask", json={"question": "What is the notice period for resignation?"})
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "needs_human_review"
    assert body["needs_human_review"] is True
    assert body["escalation_ticket_id"] == "ESC-MOCK1234"