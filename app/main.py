from fastapi import FastAPI, File, HTTPException, UploadFile
from app.models.query import QuestionRequest, QuestionResponse, SearchQuery
from app.services.ingest_service import ingest_pdf
from app.services.rag_service import answer_question
from app.services.vector_service import search_chunks
from app.services.escalation_service import list_escalation_tickets

app = FastAPI(
    title="Enterprise Knowledge Intelligence API",
    version="0.2.0",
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


@app.post("/ingest")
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

@app.get("/escalations")
def get_escalations(status: str | None = None):
    tickets = list_escalation_tickets(status=status)
    return {
        "count": len(tickets),
        "tickets": tickets,
    }