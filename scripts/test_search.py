from app.services.vector_service import search_chunks

query = "What is the remote work policy?"

results = search_chunks(query)

for i in range(len(results["documents"][0])):

    print("\n-------------------------")
    print("Result:", i + 1)
    print("Chunk ID:", results["ids"][0][i])
    print("Page:", results["metadatas"][0][i]["page"])
    print("Source:", results["metadatas"][0][i]["source"])
    print("Distance:", results["distances"][0][i])
    print("Text:")
    print(results["documents"][0][i])