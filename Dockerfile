FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    CITAS_CONFIG=/app/negocio.ejemplo.json \
    CITAS_DB=/data/citas.db

WORKDIR /app

COPY pyproject.toml negocio.ejemplo.json ./
COPY citas ./citas

RUN mkdir -p /data && useradd --create-home --uid 1000 botuser && chown -R botuser:botuser /app /data

USER botuser

VOLUME ["/data"]

CMD ["python", "-m", "citas"]
