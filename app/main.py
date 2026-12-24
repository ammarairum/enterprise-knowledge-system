import hmac
import html
import os
from pathlib import Path

from fastapi import Depends, FastAPI, File, Header, HTTPException, UploadFile, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, EmailStr

from app.models.query import QuestionRequest, QuestionResponse, SearchQuery
from app.services.escalation_service import (
    create_escalation_ticket,
    get_ticket_public_status,
    list_escalation_tickets,
    mark_ticket_reviewed,
    sync_email_replies,
)
from app.services.ingest_service import ingest_pdf
from app.services.rag_service import answer_question
from app.services.vector_service import search_chunks

app = FastAPI(
    title="Enterprise Knowledge Intelligence API",
    version="0.2.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 1x1 transparent PNG for email open tracking
ONE_BY_ONE_PNG = bytes.fromhex(
    "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489"
    "0000000a49444154789c63000100000500010d0a2db40000000049454e44ae426082"
)


class EscalationCreateRequest(BaseModel):
    question: str
    reason: str = "insufficient_context_or_missing_sources"
    confidence: float = 0.0
    requester_email: EmailStr


def require_admin_key(
    x_admin_key: str | None = Header(default=None, alias="X-Admin-Key"),
) -> None:
    expected_key = os.getenv("ADMIN_API_KEY")
    if not expected_key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Admin API key is not configured.",
        )
    if not x_admin_key or not hmac.compare_digest(x_admin_key, expected_key):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing admin API key.",
        )


@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "service": "enterprise-knowledge-api",
    }


@app.post("/search")
def search(query: SearchQuery):
    results = search_chunks(query.query)
    return results


@app.post("/ask", response_model=QuestionResponse)
def ask_question(request: QuestionRequest):
    try:
        result = answer_question(request.question)

        return {
            "question": request.question,
            "answer": result["answer"],
            "sources": result["sources"],
            "status": result["status"],
            "confidence": result["confidence"],
            "needs_human_review": result["needs_human_review"],
            "escalation_reason": result["escalation_reason"],
            "escalation_ticket_id": result.get("escalation_ticket_id"),
        }

    except Exception as error:
        print(f"Error while processing /ask: {error}")

        raise HTTPException(
            status_code=503,
            detail="The question-answering service is temporarily unavailable.",
        )


@app.post("/ingest", dependencies=[Depends(require_admin_key)])
async def ingest_document(file: UploadFile = File(...)):
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(
            status_code=400,
            detail="Only PDF files are supported.",
        )

    try:
        file_bytes = await file.read()
        if not file_bytes:
            raise HTTPException(
                status_code=400,
                detail="Uploaded file is empty.",
            )

        return ingest_pdf(file.filename, file_bytes)

    except HTTPException:
        raise
    except Exception as error:
        print(f"Error while processing /ingest: {error}")
        raise HTTPException(
            status_code=500,
            detail="Failed to ingest document.",
        )


@app.post("/escalations")
def create_manual_escalation(payload: EscalationCreateRequest):
    ticket = create_escalation_ticket(
        question=payload.question,
        reason=payload.reason,
        confidence=payload.confidence,
        requester_email=payload.requester_email,
    )
    return {
        "ticket_id": ticket["ticket_id"],
        "status": ticket["status"],
        "assigned_to": ticket["assigned_to"],
        "requester_email": ticket["requester_email"],
        "email_status": ticket["email_status"],
        "message": (
            f"Ticket {ticket['ticket_id']} created and sent. "
            f"Please keep an eye on your email ({ticket['requester_email']})."
        ),
    }


@app.get("/escalations", dependencies=[Depends(require_admin_key)])
def get_escalations(status: str | None = None):
    tickets = list_escalation_tickets(status=status)
    return {
        "count": len(tickets),
        "tickets": tickets,
    }


@app.get("/escalations/{ticket_id}/status")
def get_public_ticket_status(ticket_id: str):
    status_data = get_ticket_public_status(ticket_id)
    if not status_data:
        raise HTTPException(status_code=404, detail="Ticket not found.")
    return status_data


@app.get("/escalations/{ticket_id}/open.png")
def track_email_open(ticket_id: str):
    mark_ticket_reviewed(ticket_id)
    return Response(content=ONE_BY_ONE_PNG, media_type="image/png")


@app.get("/escalations/{ticket_id}/review", response_class=HTMLResponse)
def mark_reviewed_link(ticket_id: str):
    ticket = mark_ticket_reviewed(ticket_id)
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found.")

    safe_id = html.escape(ticket_id)
    safe_status = html.escape(str(ticket["status"]))
    safe_requester = html.escape(str(ticket.get("requester_email") or "Not provided"))

    return f"""<!doctype html>
<html lang="en">
  <head>
    <meta charset="utf-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <title>Ticket Reviewed · {safe_id}</title>
  </head>
  <body style="margin:0;padding:40px 16px;background:#f4f6fa;font-family:'Segoe UI',system-ui,-apple-system,sans-serif;color:#0f172a;">
    <div style="max-width:480px;margin:0 auto;background:#ffffff;border:1px solid #e2e8f0;border-radius:14px;overflow:hidden;box-shadow:0 8px 24px rgba(15,23,42,0.06);">
      <div style="background:#0f172a;color:#ffffff;padding:18px 24px;">
        <div style="font-size:12px;letter-spacing:0.06em;text-transform:uppercase;color:#93c5fd;font-weight:600;">Enterprise Knowledge System</div>
        <div style="font-size:18px;font-weight:700;margin-top:4px;">Ticket Marked as Reviewed</div>
      </div>
      <div style="padding:24px;font-size:14px;line-height:1.6;">
        <p style="margin:0 0 10px;"><strong>Ticket ID:</strong> <code>{safe_id}</code></p>
        <p style="margin:0 0 10px;"><strong>Status:</strong> {safe_status}</p>
        <p style="margin:0 0 16px;"><strong>Employee Email:</strong> {safe_requester}</p>
        <p style="margin:0;color:#64748b;font-size:13px;">
          Open the Admin Console and click <strong>Refresh</strong> to see the updated status. To resolve this ticket and send the answer to the employee, reply to the escalation email keeping <code>{safe_id}</code> in the subject, then click <strong>Sync Replies</strong>.
        </p>
      </div>
    </div>
  </body>
</html>"""


@app.post("/escalations/sync-replies", dependencies=[Depends(require_admin_key)])
def sync_replies():
    updated = sync_email_replies()
    return {"updated": updated}


FRONTEND_DIR = Path(__file__).resolve().parents[1] / "frontend"
if FRONTEND_DIR.exists():
    app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")