FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .

# Install CPU-only PyTorch first
RUN --mount=type=cache,target=/root/.cache/pip \
    pip install --default-timeout=1000 torch==2.14.0+cpu \
    --index-url https://download.pytorch.org/whl/cpu

# Install application dependencies
RUN --mount=type=cache,target=/root/.cache/pip \
    pip install --default-timeout=1000 -r requirements.txt

# Copy application files
COPY app ./app
COPY scripts ./scripts
COPY data ./data

# Copy container startup script
COPY start.sh .

EXPOSE 8000

# Index documents first, then start FastAPI
CMD ["sh", "start.sh"]