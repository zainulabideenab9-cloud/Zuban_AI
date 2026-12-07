FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PORT=8080

WORKDIR /app

# A fixed, unprivileged UID keeps the runtime independent of image defaults.
RUN groupadd --system --gid 10001 zuban \
    && useradd --system --uid 10001 --gid zuban --home-dir /app --no-create-home zuban

COPY pyproject.toml README.md ./
COPY --chown=zuban:zuban src ./src
# /health/ready checks this path at runtime; keep it inside the image.
COPY --chown=zuban:zuban data/registry ./data/registry

RUN python -m pip install --no-cache-dir '.[postgres]' \
    && chown -R zuban:zuban /app

USER 10001:10001

EXPOSE 8080

# Cloud Run supplies PORT. The fallback also supports local `docker run`.
CMD ["sh", "-c", "exec uvicorn zuban_ai.main:app --host 0.0.0.0 --port \"${PORT:-8080}\""]
