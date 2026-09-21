from pypdf import PdfReader
import os


def load_and_chunk_document(file_path):

    # Load PDF
    reader = PdfReader(file_path)

    full_text = ""
    documents = []

    # Extract text page by page
    for page_number, page in enumerate(reader.pages, start=1):

        page_text = page.extract_text()

        if page_text:
            full_text += page_text

            document = {
                "text": page_text,
                "page": page_number,
                "source": os.path.basename(file_path)
            }

            documents.append(document)

    # Chunking
    chunks = []

    chunk_size = 500
    chunk_overlap = 100
    step = chunk_size - chunk_overlap
    chunk_id = 0

    for document in documents:

        text = document["text"]

        for start in range(0, len(text), step):

            chunk_text = text[start:start + chunk_size]

            chunk = {
                "text": chunk_text,
                "page": document["page"],
                "source": document["source"],
                "chunk_id": chunk_id
            }

            chunks.append(chunk)

            chunk_id += 1

    return chunks