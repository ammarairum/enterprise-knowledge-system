from app.services.vector_service import search_chunks


queries = [
    "Can I work from another country?",
    "How many annual leave days do employees receive?",
    "What should I do after a security incident?",
    "Does every employee receive a free Tesla?"
]


for query in queries:

    results = search_chunks(query)

    print("\n======================================")
    print("QUERY:", query)
    print("======================================")

    for i in range(len(results["ids"][0])):

        print(f"\nResult {i + 1}")
        print("Chunk ID:", results["ids"][0][i])
        print("Distance:", results["distances"][0][i])
        print("Text:")
        print(results["documents"][0][i][:200])