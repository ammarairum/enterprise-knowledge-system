from app.services.rag_service import answer_question

question = "Does the company give every employee a free Tesla?"

answer = answer_question(question)

print("QUESTION:")
print(question)

print("\n----- RAG ANSWER -----")
print(answer)