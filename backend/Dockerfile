FROM python:3.12-slim AS base
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY backend/requirements.txt backend/constraints.txt backend/
COPY catalog_rag/requirements.txt catalog_rag/
RUN python -m pip install --no-cache-dir -r backend/requirements.txt -r catalog_rag/requirements.txt
COPY backend/*.py backend/
COPY frontend/admin/ frontend/admin/
COPY catalog_rag/*.py catalog_rag/openedu.json catalog_rag/

COPY API-CONTRACT.json ./
FROM base AS checks
COPY backend/requirements-test.txt backend/
RUN python -m pip install --no-cache-dir -r backend/requirements-test.txt
COPY backend/tests/ backend/tests/
COPY catalog_rag/tests/test_backend.py catalog_rag/tests/
RUN python -m pytest -q backend/tests catalog_rag/tests/test_backend.py && \
    python -m catalog_rag --demo --db /tmp/demo.sqlite3

FROM base AS runtime
COPY --from=checks /tmp/demo.sqlite3 /app/demo.sqlite3
RUN mkdir -p /var/lib/puls && chown 10001:10001 /var/lib/puls
USER 10001:10001
EXPOSE 8000
CMD ["python", "-m", "backend.local", "--container"]
