# Enterprise Knowledge System

A containerized **Retrieval-Augmented Generation (RAG) API** that transforms company documents into a searchable knowledge base and generates grounded answers with document and page-level source attribution.

The system ingests PDF documents, chunks and embeds their content, stores the embeddings in ChromaDB, retrieves relevant information for a user query, and uses an LLM to generate an answer based only on the retrieved company knowledge. When context is insufficient, it automatically escalates the query for human review.

---

## Architecture

![Enterprise Knowledge System Architecture](docs/Architecture_Diagram.png)

The system is structured across three core workflows:

### 1. Document Ingestion Pipeline

```text
PDF Documents (POST /ingest or Local Folder)
     ↓
Validation & PyPDF Extraction
     ↓
Text Chunking (Size: 500, Overlap: 100)
     ↓
SentenceTransformer (all-MiniLM-L6-v2)
     ↓
384-dimensional Embeddings
     ↓
ChromaDB Vector Store (Source & Page Metadata)
```

### 2. Query / RAG Pipeline & Confidence Guardrail

```text
User Question
     ↓
FastAPI /ask
     ↓
Query Embedding
     ↓
Semantic Search (ChromaDB)
     ↓
Relevance & Confidence Filter
     ↓
   ┌─────────────────────────────────────────┐
   │                                         │
Sufficient Context Found             Insufficient Context
   │                                         │
   ↓                                         ↓
Context Construction               Create Escalation Ticket
   ↓                               (data/escalations.json)
Groq LLM (openai/gpt-oss-20b)                 ↓
   ↓                               status: needs_human_review
Grounded Answer + Sources
```

### 3. Human Triage Loop

```text
GET /escalations (optional ?status=needs_human_review)
     ↓
Read, filter, and review logged escalation tickets
```

---

## Features

- **Multi-Document PDF Ingestion:** Upload via `POST /ingest` API or auto-index local files on startup.
- **Semantic Vector Search:** Text chunking and embedding via `all-MiniLM-L6-v2` stored in ChromaDB.
- **Relevance & Confidence Guardrail:** Rejects ungrounded or out-of-bounds questions instead of hallucinating.
- **Automated Human Escalation:** Automatically logs low-confidence questions into `data/escalations.json` with status `needs_human_review`.
- **Triage Endpoint:** View and filter escalated tickets via `GET /escalations?status=needs_human_review`.
- **Source Attribution:** Returns exact document names and page numbers used to ground each answer.
- **Automated Testing:** Dedicated Pytest suite (`scripts/test_smoke.py`) testing the entire API contract.
- **Docker Ready:** Completely containerized with startup ingestion scripts.

---

## Tech Stack

| Technology | Purpose |
|---|---|
| **Python** | Core application runtime |
| **FastAPI** | REST API & routing |
| **Pydantic** | Request & response schema validation |
| **PyPDF** | Document text extraction |
| **Sentence Transformers** | Text embeddings generation (`all-MiniLM-L6-v2`) |
| **ChromaDB** | Vector database & metadata storage |
| **Groq API** | High-performance LLM inference (`openai/gpt-oss-20b`) |
| **Pytest** | Smoke and integration testing |
| **Docker** | Containerization & environment consistency |

---

## Project Structure

```text
enterprise_knowledge_system/
│
├── app/
│   ├── __init__.py
│   ├── main.py
│   │
│   ├── models/
│   │   ├── __init__.py
│   │   └── query.py
│   │
│   └── services/
│       ├── __init__.py
│       ├── document_service.py
│       ├── escalation_service.py
│       ├── ingest_service.py
│       ├── vector_service.py
│       └── rag_service.py
│
├── data/
│   ├── company_policy.pdf
│   └── employee_benefits.pdf
│
├── docs/
│   └── Architecture_Diagram.png
│
├── scripts/
│   ├── __init__.py
│   ├── index_document.py
│   ├── inspect_document.py
│   ├── test_context.py
│   ├── test_embeddings.py
│   ├── test_llm.py
│   ├── test_rag.py
│   ├── test_relevance_filter.py
│   ├── test_retrieval_quality.py
│   ├── test_search.py
│   └── test_smoke.py
│
├── .dockerignore
├── .env.example
├── .gitignore
├── Dockerfile
├── requirements.txt
├── start.sh
└── README.md
```

---

## API Endpoints & Usage

### 1. Health Check
```http
GET /health
```
Response:
```json
{
  "status": "healthy"
}
```

### 2. Ingest Document
```http
POST /ingest
```
Upload a PDF document via multipart form-data. Validates that files are non-empty PDFs.

### 3. Ask a Grounded Question
```http
POST /ask
```
**Request:**
```json
{
  "question": "What is the annual professional development budget?"
}
```

**Response (Grounded Answer):**
```json
{
  "question": "What is the annual professional development budget?",
  "answer": "The annual professional development budget is AED 3,000.",
  "sources": [
    {
      "source": "employee_benefits.pdf",
      "page": 1
    }
  ]
}
```

**Response (Low Confidence / Escalated):**
```json
{
  "question": "What is the return policy on office laptops?",
  "answer": "No sufficiently relevant information was found in the available company documents.",
  "status": "needs_human_review",
  "sources": []
}
```

### 4. View Escalation Tickets
```http
GET /escalations
GET /escalations?status=needs_human_review
```
Response:
```json
[
  {
    "ticket_id": "esc_1712345678",
    "question": "What is the return policy on office laptops?",
    "status": "needs_human_review",
    "timestamp": "2024-04-15T10:20:00Z"
  }
]
```

---

## Running with Docker

### 1. Create the Environment File
On Windows PowerShell:
```powershell
Copy-Item .env.example .env
```
On Linux / macOS:
```bash
cp .env.example .env
```
Provide your Groq API key:
```env
GROQ_API_KEY=your_actual_groq_api_key_here
```

### 2. Build the Docker Image
```bash
docker build -t enterprise-knowledge-api .
```

### 3. Run the Container
```bash
docker run --rm -p 8000:8000 --env-file .env enterprise-knowledge-api
```
The container automatically triggers `start.sh` to index local PDF documents before booting FastAPI.

### 4. Access API Documentation
Open your browser at [http://localhost:8000/docs](http://localhost:8000/docs).

---

## Running Locally

1. **Install Dependencies:**
   ```bash
   pip install -r requirements.txt
   ```

2. **Setup Environment:**
   Create `.env` file with `GROQ_API_KEY`.

3. **Index Existing Documents:**
   ```bash
   python -m scripts.index_document
   ```

4. **Start the Server:**
   ```bash
   python -m uvicorn app.main:app --reload
   ```

---

## Running Smoke Tests

Run the automated test suite verifying core endpoint contracts, validation rules, and escalation mechanics:
```bash
python -m pytest scripts/test_smoke.py -v
```

---

## Security & Git Hygiene

Sensitive configuration, runtime files, and caches are strictly excluded from version control via `.gitignore`:
- Virtual environment (`.venv/`)
- API keys & secrets (`.env`)
- Python & Pytest caches (`__pycache__/`, `.pytest_cache/`)
- Vector database (`chroma_db/`, `data/chroma/`)
- Ingestion artifacts & tickets (`data/*.pdf`, `data/escalations.json`, `data/ingested_files.json`)

---

## Disclaimer

The PDF documents included in this repository are **fictional training documents** created for demonstration purposes and do not represent real company policies.

---

## Author

Built as an AI engineering portfolio project demonstrating end-to-end RAG architecture, vector search, document ingestion APIs, confidence-based escalation, source attribution, automated testing, and containerized deployment.