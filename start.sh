#!/bin/sh
set -e

echo "Indexing company documents..."
python -m scripts.index_document

echo "Starting Enterprise Knowledge API..."
exec uvicorn app.main:app --host 0.0.0.0 --port 8000