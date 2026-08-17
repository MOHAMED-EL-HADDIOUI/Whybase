# Whybase — API server + dashboard
#
# Build:  docker build -t whybase .
# Run:    docker run -p 8000:8000 -v whybase-data:/app/data \
#           -e OPENAI_API_KEY=... -e API_KEY=... \
#           -e CHROMA_PERSIST_DIRECTORY=/app/data/chroma_db \
#           -e CORS_ORIGINS=https://dashboard.example.com \
#           whybase
#
# Note: the image includes sentence-transformers (~2 GB with torch) for the
# local embedding fallback. Mount ./chroma_db (or CHROMA_PERSIST_DIRECTORY)
# and the SQLite state store as a volume — they are the system's memory.

# ---------- Stage 1: build the React dashboard ----------
FROM node:20-alpine AS frontend-build
WORKDIR /build
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
# Vite inlines VITE_* at build time; defaults work for same-origin deployments.
RUN npm run build

# ---------- Stage 2: backend runtime ----------
FROM python:3.11-slim
WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

# curl for the container healthcheck
RUN apt-get update && apt-get install -y --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY config.py main.py api_server.py query_agent.py ./
COPY api/ ./api/
COPY detector/ ./detector/
COPY ingestors/ ./ingestors/
COPY models/ ./models/
COPY processing/ ./processing/
COPY processors/ ./processors/
COPY storage/ ./storage/
COPY tracking/ ./tracking/

# Serve the built dashboard + API from one container
COPY --from=frontend-build /build/dist ./static

# Persistent state: Chroma collection + SQLite state store + logs
VOLUME /app/data
ENV CHROMA_PERSIST_DIRECTORY=/app/data/chroma_db \
    TRANSCRIPT_DIRECTORY=/app/data/transcripts

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
    CMD curl -fsS http://localhost:8000/health || exit 1

# Run as a non-root user; /app/data is mounted as a volume and must stay
# writable by this user (e.g. chown it to uid 1000 on the host if needed).
RUN useradd --create-home --uid 1000 whybase \
    && mkdir -p /app/data \
    && chown -R whybase:whybase /app
USER whybase

CMD ["uvicorn", "api_server:app", "--host", "0.0.0.0", "--port", "8000"]
