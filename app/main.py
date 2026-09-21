from fastapi import FastAPI, HTTPException
from app.models.query import SearchQuery
from app.services.vector_service import search_chunks
from app.models.query import QuestionRequest, QuestionResponse
from app.services.rag_service import answer_question

app = FastAPI(
    title="Enterprise Knowledge Intelligence API",
    version="0.1.0"
)


@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "service": "enterprise-knowledge-api"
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
            "sources": result["sources"]
        }

    except Exception as error:

        print(f"Error while processing /ask: {error}")

        raise HTTPException(
            status_code=503,
            detail="The question-answering service is temporarily unavailable."
        )