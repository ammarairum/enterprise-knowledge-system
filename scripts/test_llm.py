from app.services.rag_service import generate_answer


answer = generate_answer(
    "Explain RAG in one sentence."
)

print(answer)