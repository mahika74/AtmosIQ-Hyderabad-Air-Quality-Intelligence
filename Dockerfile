# Build the React interface, then package it with the read-only FastAPI service.
FROM node:22-alpine AS frontend-build
WORKDIR /build/frontend
COPY frontend/package.json ./package.json
RUN npm install --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

FROM python:3.13-slim AS runtime
ENV PYTHONPATH=/app/backend \
    ATMOSIQ_ENV=production \
    PORT=8000 \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1
WORKDIR /app

COPY backend/requirements-runtime.txt /app/backend/requirements-runtime.txt
RUN pip install --no-cache-dir -r /app/backend/requirements-runtime.txt \
    && useradd --system --uid 10001 --create-home atmosiq

COPY --chown=atmosiq:atmosiq backend/app/ /app/backend/app/
COPY --chown=atmosiq:atmosiq data/config/ /app/data/config/
COPY --chown=atmosiq:atmosiq data/source_manifest.csv /app/data/source_manifest.csv
COPY --chown=atmosiq:atmosiq data/processed/ /app/data/processed/
COPY --chown=atmosiq:atmosiq data/reports/ /app/data/reports/
COPY --from=frontend-build --chown=atmosiq:atmosiq /build/frontend/dist/ /app/frontend/dist/

USER atmosiq
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health', timeout=3)" || exit 1

CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
