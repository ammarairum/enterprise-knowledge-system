import email
import html
import imaplib
import json
import logging
import os
import re
import smtplib
from datetime import datetime, timezone
from email.header import decode_header
from email.message import EmailMessage
from pathlib import Path
from urllib.parse import quote
from uuid import uuid4

try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:
    pass

logger = logging.getLogger(__name__)

ESCALATIONS_PATH = Path("data/escalations.json")
RESOLVED_KNOWLEDGE_PATH = Path("data/resolved_knowledge.json")
TICKET_ID_RE = re.compile(r"ESC-[A-Z0-9]{8}")

_SIGNATURE_STOP_RE = re.compile(
    r"^(?:--|—|thanks[,!]?|thank you[,!]?|best regards[,!]?|regards[,!]?|sincerely[,!]?|sent from my\b)",
    re.IGNORECASE,
)


def _load_tickets() -> list[dict]:
    if not ESCALATIONS_PATH.exists():
        return []
    try:
        data = json.loads(ESCALATIONS_PATH.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except Exception:
        logger.exception("Failed to load escalations from %s", ESCALATIONS_PATH)
        return []


def _save_tickets(tickets: list[dict]) -> None:
    ESCALATIONS_PATH.parent.mkdir(parents=True, exist_ok=True)
    ESCALATIONS_PATH.write_text(json.dumps(tickets, indent=2), encoding="utf-8")


def load_resolved_knowledge() -> list[dict]:
    if not RESOLVED_KNOWLEDGE_PATH.exists():
        return []
    try:
        data = json.loads(RESOLVED_KNOWLEDGE_PATH.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except Exception:
        logger.exception("Failed to load resolved knowledge from %s", RESOLVED_KNOWLEDGE_PATH)
        return []


def record_resolved_knowledge(ticket: dict, answer_text: str) -> None:
    cleaned = _clean_reply_body(answer_text or "")
    if not cleaned:
        return

    tid = ticket["ticket_id"]
    entries = [e for e in load_resolved_knowledge() if e.get("ticket_id") != tid]
    entries.append(
        {
            "ticket_id": tid,
            "question": ticket.get("question", ""),
            "answer": cleaned,
            "requester_email": ticket.get("requester_email"),
            "resolved_at": ticket.get("resolved_at") or datetime.now(timezone.utc).isoformat(),
            "source_label": f"Previous Response ({tid})",
            "stale": False,
            "stale_reason": None,
        }
    )
    RESOLVED_KNOWLEDGE_PATH.parent.mkdir(parents=True, exist_ok=True)
    RESOLVED_KNOWLEDGE_PATH.write_text(json.dumps(entries, indent=2), encoding="utf-8")


def mark_resolved_knowledge_stale(reason: str = "policy_document_reingested") -> int:
    entries = load_resolved_knowledge()
    if not entries:
        return 0

    marked = 0
    now_iso = datetime.now(timezone.utc).isoformat()
    for entry in entries:
        if not entry.get("stale"):
            entry["stale"] = True
            entry["stale_reason"] = reason
            entry["marked_stale_at"] = now_iso
            marked += 1

    if marked:
        RESOLVED_KNOWLEDGE_PATH.parent.mkdir(parents=True, exist_ok=True)
        RESOLVED_KNOWLEDGE_PATH.write_text(json.dumps(entries, indent=2), encoding="utf-8")
        logger.info("Marked %d resolved knowledge entries as stale (%s)", marked, reason)
    return marked


def _decode_header_value(value: str | None) -> str:
    if not value:
        return ""
    parts = decode_header(value)
    return "".join(
        part.decode(enc or "utf-8", errors="ignore") if isinstance(part, bytes) else part
        for part, enc in parts
    ).strip()


def _build_email_handoff(
    ticket_id: str,
    question: str,
    reason: str,
    confidence: float,
    requester_email: str | None = None,
) -> dict:
    assigned_to = os.getenv("ESCALATION_CONTACT_EMAIL", "ammararaja224@gmail.com")
    public_base = os.getenv("PUBLIC_BASE_URL", "http://127.0.0.1:8000").rstrip("/")
    review_url = f"{public_base}/escalations/{ticket_id}/review"
    pixel_url = f"{public_base}/escalations/{ticket_id}/open.png"

    employee_email = requester_email or "Not provided"
    reply_subject = f"Re: [Knowledge Escalation {ticket_id}] Answer to your query"
    reply_mailto = (
        f"mailto:{requester_email}?subject={quote(reply_subject)}"
        if requester_email
        else ""
    )

    subject = f"[Knowledge Escalation {ticket_id}] Human Review Needed"
    body = (
        f"Hello,\n\n"
        f"An employee question could not be answered confidently from the current company documents "
        f"and needs human review.\n\n"
        f"--- ESCALATION DETAILS ---\n"
        f"Ticket ID: {ticket_id}\n"
        f"Employee Email: {employee_email}\n"
        f"Reason: {reason}\n"
        f"Confidence Score: {confidence}\n\n"
        f"--- EMPLOYEE QUESTION ---\n"
        f"{question}\n\n"
        f"--- ACTIONS ---\n"
        f"1. Mark as Reviewed: {review_url}\n"
        f"2. Reply directly to this email keeping '{ticket_id}' in the subject to resolve "
        f"the ticket and send the answer to {employee_email}.\n"
    )

    safe_ticket_id = html.escape(ticket_id)
    safe_reason = html.escape(reason)
    safe_question = html.escape(question)
    safe_assigned_to = html.escape(assigned_to)

    reply_btn_html = (
        f"<a href='{html.escape(reply_mailto)}' style='display:inline-block;padding:10px 18px;"
        f"border-radius:8px;background:#2563eb;color:#ffffff;text-decoration:none;font-weight:600;"
        f"font-size:13px;margin-right:10px;'>Reply to Employee</a>"
        if reply_mailto
        else ""
    )

    employee_email_html = (
        f"<a href='mailto:{html.escape(requester_email)}' style='color:#2563eb;text-decoration:none;'>"
        f"{html.escape(requester_email)}</a>"
        if requester_email
        else "<span style='color:#94a3b8;'>Not provided</span>"
    )

    html_body = f"""<!doctype html>
<html>
  <body style="margin:0;padding:24px;background:#f4f6fa;font-family:'Segoe UI',system-ui,-apple-system,sans-serif;color:#0f172a;">
    <div style="max-width:580px;margin:0 auto;background:#ffffff;border:1px solid #e2e8f0;border-radius:14px;overflow:hidden;">
      <div style="background:#0f172a;color:#ffffff;padding:18px 24px;">
        <div style="font-size:12px;letter-spacing:0.06em;text-transform:uppercase;color:#93c5fd;font-weight:600;">
          Enterprise Knowledge System
        </div>
        <div style="font-size:18px;font-weight:700;margin-top:4px;">
          Human Review Required · {safe_ticket_id}
        </div>
      </div>

      <div style="padding:24px;">
        <p style="margin:0 0 16px;font-size:14px;line-height:1.5;color:#334155;">
          An employee question could not be answered confidently from the current company documents and needs your review.
        </p>

        <table style="width:100%;border-collapse:collapse;margin-bottom:18px;font-size:13.5px;">
          <tr>
            <td style="padding:8px 0;color:#64748b;width:150px;border-bottom:1px solid #f1f5f9;"><strong>Ticket ID</strong></td>
            <td style="padding:8px 0;border-bottom:1px solid #f1f5f9;"><code>{safe_ticket_id}</code></td>
          </tr>
          <tr>
            <td style="padding:8px 0;color:#64748b;border-bottom:1px solid #f1f5f9;"><strong>Employee Email</strong></td>
            <td style="padding:8px 0;border-bottom:1px solid #f1f5f9;">{employee_email_html}</td>
          </tr>
          <tr>
            <td style="padding:8px 0;color:#64748b;border-bottom:1px solid #f1f5f9;"><strong>Reason</strong></td>
            <td style="padding:8px 0;border-bottom:1px solid #f1f5f9;">{safe_reason}</td>
          </tr>
          <tr>
            <td style="padding:8px 0;color:#64748b;"><strong>Confidence Score</strong></td>
            <td style="padding:8px 0;">{confidence}</td>
          </tr>
        </table>

        <div style="background:#f8fafc;border:1px solid #e2e8f0;border-radius:10px;padding:14px 16px;margin-bottom:20px;">
          <div style="font-size:11.5px;text-transform:uppercase;letter-spacing:0.05em;color:#64748b;font-weight:700;margin-bottom:6px;">
            Employee Question
          </div>
          <div style="font-size:14.5px;font-weight:600;color:#0f172a;line-height:1.5;">
            {safe_question}
          </div>
        </div>

        <div style="margin-bottom:18px;">
          {reply_btn_html}
          <a href="{html.escape(review_url)}" style="display:inline-block;padding:10px 18px;border-radius:8px;background:#ffffff;color:#0f172a;border:1px solid #cbd5e1;text-decoration:none;font-weight:600;font-size:13px;">
            Mark as Reviewed
          </a>
        </div>

        <p style="margin:0;font-size:12.5px;color:#64748b;line-height:1.5;">
          To resolve this ticket and send the answer to the employee, reply to this email while keeping <strong>{safe_ticket_id}</strong> in the subject.
        </p>
      </div>

      <div style="background:#f8fafc;border-top:1px solid #e2e8f0;padding:12px 24px;font-size:11.5px;color:#94a3b8;">
        Automated escalation from Enterprise Knowledge System · Assigned to {safe_assigned_to}
      </div>
    </div>
    <img src="{html.escape(pixel_url)}" width="1" height="1" alt="" style="display:none;" />
  </body>
</html>"""

    mailto_url = (
        f"mailto:{assigned_to}"
        f"?subject={quote(subject)}"
        f"&body={quote(body)}"
    )

    return {
        "assigned_to": assigned_to,
        "email_status": "mailto_drafted",
        "email_subject": subject,
        "email_body": body,
        "email_html": html_body,
        "mailto_url": mailto_url,
    }


def _send_via_smtp(
    smtp_host: str,
    smtp_port: int,
    smtp_user: str,
    smtp_password: str,
    msg: EmailMessage,
) -> None:
    if smtp_port == 465:
        with smtplib.SMTP_SSL(smtp_host, smtp_port, timeout=15) as server:
            server.login(smtp_user, smtp_password)
            server.send_message(msg)
    else:
        with smtplib.SMTP(smtp_host, smtp_port, timeout=15) as server:
            server.ehlo()
            server.starttls()
            server.ehlo()
            server.login(smtp_user, smtp_password)
            server.send_message(msg)


def _send_smtp_email(ticket: dict) -> tuple[bool, str | None]:
    smtp_host = os.getenv("SMTP_HOST", "smtp.gmail.com")
    smtp_port = int(os.getenv("SMTP_PORT", "587"))
    smtp_user = os.getenv("SMTP_USER")
    smtp_password = (os.getenv("SMTP_PASSWORD") or "").replace(" ", "")

    if not smtp_user or not smtp_password:
        logger.warning("SMTP credentials not configured; skipping escalation email for %s", ticket["ticket_id"])
        return False, "SMTP credentials not configured."

    msg = EmailMessage()
    msg["From"] = smtp_user
    msg["To"] = ticket["assigned_to"]
    if ticket.get("requester_email"):
        msg["Reply-To"] = ticket["requester_email"]
    msg["Subject"] = ticket["email_subject"]
    msg.set_content(ticket["email_body"])
    msg.add_alternative(ticket["email_html"], subtype="html")

    try:
        _send_via_smtp(smtp_host, smtp_port, smtp_user, smtp_password, msg)
        return True, None
    except Exception as exc:
        logger.exception("SMTP escalation send failed for %s", ticket["ticket_id"])
        return False, str(exc)


def _send_resolution_to_employee(ticket: dict, answer_text: str) -> tuple[bool, str | None]:
    requester = ticket.get("requester_email")
    smtp_host = os.getenv("SMTP_HOST", "smtp.gmail.com")
    smtp_port = int(os.getenv("SMTP_PORT", "587"))
    smtp_user = os.getenv("SMTP_USER")
    smtp_password = (os.getenv("SMTP_PASSWORD") or "").replace(" ", "")

    if not requester:
        return False, "No requester email attached to ticket."
    if not smtp_user or not smtp_password:
        logger.warning("SMTP credentials not configured; skipping employee notification for %s", ticket["ticket_id"])
        return False, "SMTP credentials not configured."

    msg = EmailMessage()
    msg["From"] = smtp_user
    msg["To"] = requester
    msg["Subject"] = f"[Resolved - {ticket['ticket_id']}] Answer to your question"
    msg.set_content(
        f"Hello,\n\n"
        f"Your escalated question has been reviewed and resolved.\n\n"
        f"Ticket ID: {ticket['ticket_id']}\n"
        f"Your Question: {ticket['question']}\n\n"
        f"Answer:\n{answer_text}\n"
    )

    try:
        _send_via_smtp(smtp_host, smtp_port, smtp_user, smtp_password, msg)
        return True, None
    except Exception as exc:
        logger.exception("SMTP resolution email failed for %s", ticket["ticket_id"])
        return False, str(exc)


def create_escalation_ticket(
    question: str,
    reason: str,
    confidence: float,
    candidate_sources: list[dict] | None = None,
    requester_email: str | None = None,
) -> dict:
    tickets = _load_tickets()
    ticket_id = f"ESC-{uuid4().hex[:8].upper()}"

    email_handoff = _build_email_handoff(
        ticket_id=ticket_id,
        question=question,
        reason=reason,
        confidence=confidence,
        requester_email=requester_email,
    )

    ticket = {
        "ticket_id": ticket_id,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "status": "open",
        "queue": "people_operations_review",
        "question": question,
        "reason": reason,
        "confidence": confidence,
        "candidate_sources": candidate_sources or [],
        "requester_email": requester_email,
        "sent_at": None,
        "reviewed_at": None,
        "resolved_at": None,
        "resolution_note": None,
        "employee_notified": False,
        "employee_notified_at": None,
        "employee_notify_error": None,
        "email_error": None,
        **email_handoff,
    }

    sent, err = _send_smtp_email(ticket)
    if sent:
        ticket["status"] = "created_and_sent"
        ticket["email_status"] = "sent"
        ticket["sent_at"] = datetime.now(timezone.utc).isoformat()
    else:
        ticket["email_status"] = "mailto_drafted"
        ticket["email_error"] = err

    tickets.append(ticket)
    _save_tickets(tickets)
    return ticket


def list_escalation_tickets(status: str | None = None) -> list[dict]:
    tickets = _load_tickets()
    if status:
        return [ticket for ticket in tickets if ticket.get("status") == status]
    return tickets


def get_ticket_public_status(ticket_id: str) -> dict | None:
    for ticket in _load_tickets():
        if ticket.get("ticket_id") == ticket_id:
            return {
                "ticket_id": ticket["ticket_id"],
                "status": ticket["status"],
                "assigned_to": ticket.get("assigned_to"),
                "requester_email": ticket.get("requester_email"),
                "email_status": ticket.get("email_status"),
                "sent_at": ticket.get("sent_at"),
                "reviewed_at": ticket.get("reviewed_at"),
                "resolved_at": ticket.get("resolved_at"),
                "employee_notified": ticket.get("employee_notified", False),
                "resolution_note": ticket.get("resolution_note"),
            }
    return None


def mark_ticket_reviewed(ticket_id: str) -> dict | None:
    tickets = _load_tickets()
    for ticket in tickets:
        if ticket.get("ticket_id") == ticket_id:
            if ticket.get("status") in ("open", "created_and_sent"):
                ticket["status"] = "reviewed"
                ticket["reviewed_at"] = datetime.now(timezone.utc).isoformat()
                _save_tickets(tickets)
            return ticket
    return None


def _extract_reply_text(msg: email.message.Message) -> str:
    if msg.is_multipart():
        for part in msg.walk():
            if part.get_content_type() == "text/plain":
                payload = part.get_payload(decode=True)
                if payload:
                    return payload.decode(errors="ignore").strip()
        for part in msg.walk():
            if part.get_content_type() == "text/html":
                payload = part.get_payload(decode=True)
                if payload:
                    text = re.sub(r"<[^>]+>", " ", payload.decode(errors="ignore"))
                    return re.sub(r"\s+", " ", text).strip()
    else:
        payload = msg.get_payload(decode=True)
        if payload:
            raw_text = payload.decode(errors="ignore").strip()
            if msg.get_content_type() == "text/html":
                raw_text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", raw_text)).strip()
            return raw_text
    return ""


def _clean_reply_body(text: str) -> str:
    lines: list[str] = []
    for line in (text or "").splitlines():
        stripped = line.strip()
        if stripped.startswith(">"):
            break
        if re.match(r"^On .+ wrote:$", stripped):
            break
        if _SIGNATURE_STOP_RE.match(stripped):
            break
        lines.append(line)
    cleaned = "\n".join(lines).strip()
    return re.sub(r"\n{3,}", "\n\n", cleaned)


def sync_email_replies() -> int:
    imap_host = os.getenv("IMAP_HOST", "imap.gmail.com")
    imap_port = int(os.getenv("IMAP_PORT", "993"))
    smtp_user = os.getenv("SMTP_USER")
    smtp_password = (os.getenv("SMTP_PASSWORD") or "").replace(" ", "")
    if not smtp_user or not smtp_password:
        logger.warning("IMAP sync skipped: SMTP/IMAP credentials not configured.")
        return 0

    tickets = _load_tickets()
    ticket_map = {
        ticket["ticket_id"]: ticket
        for ticket in tickets
        if ticket.get("status") != "resolved"
    }
    if not ticket_map:
        return 0

    updated = 0
    resolved_to_record: list[tuple[dict, str]] = []
    seen_ids: set[str] = set()
    try:
        with imaplib.IMAP4_SSL(imap_host, imap_port) as mail:
            mail.login(smtp_user, smtp_password)
            for mailbox in ("INBOX", '"[Gmail]/All Mail"'):
                status, _ = mail.select(mailbox)
                if status != "OK":
                    logger.warning("IMAP mailbox select failed for %s: %s", mailbox, status)
                    continue
                _, data = mail.search(None, "ALL")
                msg_nums = (data[0] or b"").split()[-50:]
                for num in msg_nums:
                    _, msg_data = mail.fetch(num, "(RFC822)")
                    raw = next((x[1] for x in msg_data if isinstance(x, tuple)), None)
                    if not raw:
                        continue

                    msg = email.message_from_bytes(raw)
                    msg_id = (msg.get("Message-ID") or "").strip()
                    dedupe_key = msg_id or f"{mailbox}:{num.decode(errors='ignore')}"
                    if dedupe_key in seen_ids:
                        continue
                    seen_ids.add(dedupe_key)

                    subject = _decode_header_value(msg.get("Subject"))
                    if "[resolved -" in subject.lower():
                        continue

                    if "re:" not in subject.lower():
                        continue

                    match = TICKET_ID_RE.search(subject)
                    if not match:
                        continue

                    tid = match.group(0)
                    ticket = ticket_map.get(tid)
                    if not ticket or ticket.get("status") == "resolved":
                        continue

                    raw_reply = _extract_reply_text(msg)
                    cleaned_reply = _clean_reply_body(raw_reply)
                    if not cleaned_reply:
                        continue

                    answer_text = cleaned_reply[:1500]
                    notified, notify_err = _send_resolution_to_employee(ticket, answer_text)
                    ticket["status"] = "resolved"
                    ticket["resolved_at"] = datetime.now(timezone.utc).isoformat()
                    ticket["resolution_note"] = answer_text[:500]
                    ticket["employee_notified"] = notified
                    ticket["employee_notified_at"] = (
                        datetime.now(timezone.utc).isoformat() if notified else None
                    )
                    ticket["employee_notify_error"] = notify_err
                    resolved_to_record.append((ticket, answer_text))
                    updated += 1
    except Exception:
        logger.exception("IMAP sync failed while checking replies")
        return 0

    if updated:
        _save_tickets(tickets)
        for ticket, answer_text in resolved_to_record:
            record_resolved_knowledge(ticket, answer_text)
    return updated