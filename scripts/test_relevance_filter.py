from app.services.vector_service import (
    search_chunks,
    filter_relevant_chunks
)


queries = [
    "Can I work from another country?",
    "How many annual leave days do employees receive?",
    "What should I do after a security incident?",
    "Does every employee receive a free Tesla?"
]


for query in queries:

    results = search_chunks(query)
    relevant_chunks = filter_relevant_chunks(results)

    print("\n======================================")
    print("QUERY:", query)
    print("Relevant chunks:", len(relevant_chunks))
    print("======================================")

    for chunk in relevant_chunks:
        print("\nChunk:", chunk["chunk_id"])
        print("Distance:", chunk["distance"])
        print("Text:", chunk["text"][:150])