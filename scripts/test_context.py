from app.services.rag_service import build_context

question = "Can I work from another country?"

context = build_context(question)

print("QUESTION:")
print(question)

print("\n----- RETRIEVED CONTEXT -----")
print(context)