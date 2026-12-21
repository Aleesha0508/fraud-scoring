
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app
ENV PYTHONPATH=/app

# XGBoost requires the OpenMP runtime.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*

# Install Python dependencies separately to improve build caching.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application code, model artifacts, scripts, and migrations.
COPY app/ ./app/
COPY src/ ./src/
COPY scripts/ ./scripts/
COPY models/ ./models/
COPY alembic/ ./alembic/
COPY alembic.ini .

EXPOSE 8000

CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 8000"]
