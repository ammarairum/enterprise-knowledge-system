# Enterprise Knowledge System

A containerized **Retrieval-Augmented Generation (RAG) API** that transforms company documents into a searchable knowledge base and generates grounded answers with document and page-level source attribution.

The system ingests PDF documents, chunks and embeds their content, stores the embeddings in ChromaDB, retrieves relevant information for a user query, and uses an LLM to generate an answer based only on the retrieved company knowledge.

---

## Architecture

![Enterprise Knowledge System Architecture](docs/Architecture_Diagram.png)

The system contains two main pipelines:

### 1. Document Ingestion Pipeline

```text
PDF Documents
     ↓
PyPDF Extraction
     ↓
Text Chunking
     ↓
SentenceTransformer
     ↓
384-dimensional Embeddings
     ↓
ChromaDB Vector Store
```

### 2. Query / RAG Pipeline

```text
User Question
     ↓
FastAPI /ask
     ↓
Query Embedding
     ↓
Semantic Search
     ↓
Relevance Filtering
     ↓
Context Construction
     ↓
Groq LLM
     ↓
Grounded Answer + Sources
```

---

## Features

- Multi-document PDF ingestion
- Automatic text extraction and chunking
- Semantic search using vector embeddings
- Persistent ChromaDB vector storage
- Relevance filtering to reject unrelated queries
- Retrieval-Augmented Generation (RAG)
- Grounded LLM responses based on retrieved context
- Document and page-level source attribution
- Input validation with Pydantic
- API error handling
- Interactive Swagger API documentation
- Dockerized deployment
- Environment-based secret management

---

## Tech Stack

| Technology | Purpose |
|---|---|
| Python | Core application |
| FastAPI | REST API |
| Pydantic | Request/response validation |
| PyPDF | PDF text extraction |
| Sentence Transformers | Text embeddings |
| all-MiniLM-L6-v2 | Embedding model |
| ChromaDB | Vector database |
| Groq | LLM inference |
| openai/gpt-oss-20b | Answer generation |
| Docker | Containerization |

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
│   └── test_search.py
│
├── .dockerignore
├── .env.example
├── .gitignore
├── Dockerfile
├── requirements.txt
├── start.sh
└── README.md
---

## API Usage

### Ask a Question

**Endpoint**

```http
POST /ask
```

**Request**

```json
{
  "question": "What is the annual professional development budget?"
}
```

**Example Response**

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

The returned sources identify the document and page used to support the generated answer.

---

## Running with Docker

### 1. Create the environment file

Copy the example configuration:

```bash
cp .env.example .env
```

On Windows PowerShell:

```powershell
Copy-Item .env.example .env
```

Then add your Groq API key:

```env
GROQ_API_KEY=your_actual_api_key
```

### 2. Build the Docker image

```bash
docker build -t enterprise-knowledge-api .
```

### 3. Run the container

```bash
docker run --rm -p 8000:8000 --env-file .env enterprise-knowledge-api
```

The container automatically indexes the documents before starting the API.

### 4. Open Swagger UI

```text
http://localhost:8000/docs
```

---

## Running Locally

Create and activate a Python virtual environment, then install the dependencies:

```bash
pip install -r requirements.txt
```

Create `.env` from `.env.example` and provide your Groq API key.

Index the documents:

```bash
python -m scripts.index_document
```

Start the API:

```bash
python -m uvicorn app.main:app --reload
```

Swagger UI will be available at:

```text
http://127.0.0.1:8000/docs
```

---

## Retrieval Safety

The system applies a relevance threshold before sending retrieved context to the LLM.

If no sufficiently relevant document chunks are found, the API returns:

```text
No sufficiently relevant information was found in the available company documents.
```

This reduces the likelihood of generating answers for questions outside the indexed company knowledge base.

The current threshold is empirically tuned for the project's current embedding model and document corpus and should be recalibrated when the corpus or embedding strategy changes.

---

## Source Attribution

Retrieved context blocks are assigned source identifiers before being sent to the LLM.

The model returns the identifiers used to support its answer, and the application maps those identifiers back to the original:

- document name
- page number

This prevents the API from simply returning every retrieved document as a citation.

---

## Docker Startup Flow

When the container starts:

```text
Container Start
      ↓
start.sh
      ↓
Discover PDFs in /data
      ↓
Extract + Chunk Documents
      ↓
Generate Embeddings
      ↓
Upsert into ChromaDB
      ↓
Start FastAPI
```

Stable, source-aware chunk IDs and ChromaDB `upsert` operations make repeated indexing idempotent for the current document set.

---

## Security

Sensitive configuration is stored in environment variables.

The real `.env` file is excluded from both Git and the Docker build context.

Only `.env.example` is committed as a configuration template.

Never commit API keys or other credentials to the repository.

---

## Current Scope

This project is a portfolio-scale implementation designed to demonstrate an end-to-end RAG architecture.

The current version:

- indexes a small collection of PDF documents
- performs synchronous document indexing at container startup
- uses a locally loaded embedding model
- uses a persistent local ChromaDB store
- exposes the knowledge system through a FastAPI REST API

For a larger production deployment, document ingestion could be moved to a separate background worker or ingestion service.

---

## Future Improvements

Potential extensions include:

- authentication and role-based access control
- document upload API
- asynchronous ingestion pipeline
- document versioning
- improved retrieval evaluation
- hybrid keyword + vector search
- reranking
- logging and observability
- automated tests and CI/CD
- cloud deployment
- scalable external vector database

---

## Disclaimer

The PDF documents included in this repository are **fictional training documents** created for development and demonstration purposes. They do not represent real company policies.

---

## Author

Built as an AI engineering portfolio project demonstrating document ingestion, vector search, Retrieval-Augmented Generation, API development, source attribution, and containerized deployment.