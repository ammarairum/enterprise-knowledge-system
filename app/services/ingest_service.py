import hashlib
import json
from pathlib import Path
from app.services.document_service import load_and_chunk_document
from app.services.vector_service import store_chunks, get_collection_count

DATA_DIR = Path("data")
REGISTRY_PATH = DATA_DIR / "ingested_files.json"


def compute_sha256(file_bytes: bytes) -> str:
    return hashlib.sha256(file_bytes).hexdigest()


def load_registry() -> dict:
    if not REGISTRY_PATH.exists():
        return {}
    return json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))


def save_registry(registry: dict) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    REGISTRY_PATH.write_text(json.dumps(registry, indent=2), encoding="utf-8")


def ingest_pdf(filename: str, file_bytes: bytes) -> dict:
    file_hash = compute_sha256(file_bytes)
    registry = load_registry()

    if file_hash in registry:
        return {
            "status": "skipped_duplicate",
            "filename": filename,
            "sha256": file_hash,
            "chunks_stored": 0,
            "total_records_in_chroma": get_collection_count(),
            "previously_ingested_as": registry[file_hash]["filename"],
        }

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    saved_path = DATA_DIR / f"{file_hash[:12]}_{filename}"
    saved_path.write_bytes(file_bytes)

    chunks = load_and_chunk_document(str(saved_path))
    for chunk in chunks:
        chunk["source"] = filename

    stored_count = store_chunks(chunks)

    registry[file_hash] = {
        "filename": filename,
        "stored_path": str(saved_path),
        "chunks_stored": stored_count,
    }
    save_registry(registry)

    return {
        "status": "ingested",
        "filename": filename,
        "sha256": file_hash,
        "chunks_generated": len(chunks),
        "chunks_stored": stored_count,
        "total_records_in_chroma": get_collection_count(),
    }