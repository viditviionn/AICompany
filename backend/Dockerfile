FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app

# git/gh used by the GitHub tool; gh is optional (real-PR mode).
RUN apt-get update && apt-get install -y --no-install-recommends git curl \
    && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml alembic.ini ./
COPY ai_company ./ai_company
COPY migrations ./migrations
RUN pip install ".[postgres,sqlite,llm,orchestration,redis,migrations,qa]"

EXPOSE 8000
CMD ["uvicorn", "ai_company.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
