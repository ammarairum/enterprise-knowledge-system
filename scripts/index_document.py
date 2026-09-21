from pathlib import Path

from app.services.document_service import load_and_chunk_document
from app.services.vector_service import store_chunks, get_collection_count


data_folder = Path("data")

pdf_files = list(data_folder.glob("*.pdf"))

all_chunks = []


for pdf_file in pdf_files:

    print(f"Processing: {pdf_file.name}")

    chunks = load_and_chunk_document(str(pdf_file))

    all_chunks.extend(chunks)


stored_count = store_chunks(all_chunks)


print("\nDocuments processed:", len(pdf_files))
print("Chunks generated:", len(all_chunks))
print("Chunks stored:", stored_count)
print("Total records in Chroma:", get_collection_count())
