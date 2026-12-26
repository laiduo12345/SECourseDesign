FROM python:3.13-slim
WORKDIR /srv
COPY backend/requirements.txt backend/
RUN pip install --no-cache-dir -r backend/requirements.txt
COPY backend/ backend/
COPY db/ db/
WORKDIR /srv/backend
USER 65532
CMD ["sh", "-ec", "python -m alembic upgrade head && unset MIGRATION_DATABASE_URL && exec python -m uvicorn app.main:app --proxy-headers --host 0.0.0.0 --port 8000"]
