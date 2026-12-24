# Enterprise Knowledge Intelligence API

A grounded Retrieval-Augmented Generation (RAG) and human-in-the-loop escalation API built with **FastAPI**, **ChromaDB**, and **Groq (`openai/gpt-oss-20b`)**. It answers company policy questions strictly from ingested PDFs, escalates low-confidence queries via email, and reuses resolved HR/admin answers using intent matching.

## Architecture Overview

```mermaid
flowchart TB
    subgraph Ingest["1. Document Ingestion Pipeline"]
        PDF["Company PDFs<br/>(Policies, HR, Guidelines)"] --> ING["POST /v1/ingest<br/>(X-Admin-Key)"]
        ING --> LOAD["PyPDF Loader & Chunker<br/>(500 chars, 100 overlap)"]
        LOAD --> EMB["SentenceTransformer<br/>(all-MiniLM-L6-v2)"]
        EMB --> DB[("ChromaDB<br/>Persistent Vector Store")]
        ING --> STALE["Mark old entries stale: true<br/>in data/resolved_knowledge.json"]
    end

    subgraph Query["2. Query / RAG & Memory Pipeline"]
        U["User / External App"] --> ASK["POST /v1/ask"]
        ASK --> VEC["Semantic Search<br/>(ChromaDB top_k)"]
        VEC --> GUARD{"Relevance & Confidence Guard<br/>(max_distance <= 1.30)"}

        GUARD -->|"Grounded Context Found"| LLM["Groq LLM (openai/gpt-oss-20b)<br/>Answer + Source Citations"]
        LLM --> OUT1["Answered Response<br/>(Document + Page)"]

        GUARD -->|"Insufficient Context / No Sources"| MEM{"Resolved Ticket Memory<br/>Intent Match (Groq LLM)<br/>skip stale entries"}
        MEM -->|"Match >= 0.65"| OUT2["Answered from Previous Response<br/>(Professional Tone + Ticket ID)"]
        MEM -->|"No Match"| ESC["Needs Human Review<br/>POST /v1/escalations"]
    end

    subgraph Loop["3. Human-in-the-Loop Email Escalation"]
        ESC --> TICK["Save to data/escalations.json<br/>Send SMTP Email to HR/Admin"]
        TICK --> HR["HR / Admin Reviews & Replies<br/>(keeping ESC-ID in subject)"]
        HR --> SYNC["POST /v1/escalations/sync-replies<br/>(IMAP Sync + Signature Sanitization)"]
        SYNC --> NOTIFY["Email Resolution to Employee"]
        SYNC --> SAVE_MEM["Save Clean Answer to<br/>data/resolved_knowledge.json"]
        SAVE_MEM -.-> MEM
    end
```

## Key Features

- **Grounded RAG with Citations:** Retrieves policy chunks from ChromaDB, filters by relevance threshold (`MAX_DISTANCE_THRESHOLD = 1.30`), computes a normalized confidence score, and returns exact source document + page citations.
- **Human-in-the-Loop Escalation:** When context is missing or ungrounded, queries are routed to human review with automated SMTP email handoff, one-click review tracking, and IMAP reply syncing.
- **Resolved Ticket Memory Reuse:** Previously resolved answers are stored in `data/resolved_knowledge.json`. Follow-up questions with matching intent are answered in a neutral, professional policy tone with a `Previous Response (<ticket_id>)` citation.
- **Reliability & Safety Guards:**
  - Structured error logging (`logging.getLogger`) across IMAP/SMTP, JSON I/O, and Groq calls—no silent failures.
  - Automatic stripping of email signatures, quoted threads, and informal phrasing before saving or reusing replies.
  - **Stale memory invalidation:** Re-ingesting a PDF via `/v1/ingest` marks existing resolved entries as `stale: true` so outdated answers are not reused.
- **Versioned API-First Design:** Public routes are versioned under `/v1/*` with typed Pydantic/OpenAPI schemas, while unversioned aliases remain temporarily for backward compatibility with the built-in Admin/UI (`frontend/index.html`).

## Why API-First?

Instead of locking the system into a single platform plugin (e.g., Slack or Teams only), exposing a versioned REST API under `/v1` lets any internal portal, chatbot, workflow automation (e.g., Zapier), or helpdesk plug in using standard HTTP/JSON and OpenAPI docs (`/docs`).

## Quickstart

### 1. Clone & Set Up Environment
```bash
git clone https://github.com/ammarairum/enterprise-knowledge-system.git
cd enterprise-knowledge-system
python -m venv .venv
# Windows PowerShell
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 2. Configure Environment Variables
Copy `.env.example` to `.env` and fill in your values:
```env
GROQ_API_KEY=your_groq_api_key_here
ADMIN_API_KEY=change_me_to_a_strong_secret_key
ESCALATION_CONTACT_EMAIL=hr@example.com

# Optional: Email handoff & reply sync
PUBLIC_BASE_URL=http://127.0.0.1:8000
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USER=your_bot_email@gmail.com
SMTP_PASSWORD=your_app_password_here
IMAP_HOST=imap.gmail.com
IMAP_PORT=993
```

### 3. Run the API
```bash
uvicorn app.main:app --reload
```
- Interactive API docs: `http://127.0.0.1:8000/docs`
- Web UI & Admin Console: `http://127.0.0.1:8000/`

## API Reference (`/v1`)

Protected admin endpoints require the `X-Admin-Key` header matching `ADMIN_API_KEY`.

| Method | Endpoint | Auth | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/v1/health` | Public | Service health check and current API version (`0.3.0`) |
| `POST` | `/v1/search` | Public | Raw semantic search against ingested ChromaDB chunks |
| `POST` | `/v1/ask` | Public | Grounded RAG QA with citations, confidence score, and resolved-memory reuse |
| `POST` | `/v1/escalations` | Public | Create a human-review escalation ticket and send SMTP handoff |
| `GET` | `/v1/escalations/{ticket_id}/status` | Public | Check public status of an escalation ticket |
| `POST` | `/v1/ingest` | `X-Admin-Key` | Ingest a policy PDF into ChromaDB and mark old resolved entries as stale |
| `GET` | `/v1/escalations` | `X-Admin-Key` | List escalation tickets (optional `?status=` filter) |
| `POST` | `/v1/escalations/sync-replies` | `X-Admin-Key` | Sync email replies via IMAP, notify employees, and save resolved memory |

## Scaling Path (Resolved Memory)

For small-to-medium ticket volumes, `data/resolved_knowledge.json` with lightweight token-overlap candidate filtering and LLM intent matching keeps deployment simple with zero extra infrastructure. At high ticket volumes, the resolved memory can be migrated to a dedicated **ChromaDB `resolved_tickets` collection** (with metadata filtering for `stale: false`) for sub-second vector pre-filtering before LLM verification.

## License

MIT