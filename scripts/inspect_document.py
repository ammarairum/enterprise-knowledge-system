from app.services.document_service import load_and_chunk_document


chunks = load_and_chunk_document("data/company_policy.pdf")

print("Total Chunks:", len(chunks))

print("\n----- FIRST CHUNK -----")
print("Chunk ID:", chunks[0]["chunk_id"])
print("Page:", chunks[0]["page"])
print("Source:", chunks[0]["source"])
print("Length:", len(chunks[0]["text"]))
print("Text:")
print(chunks[0]["text"])