FROM node:22-bookworm-slim AS web-build

WORKDIR /build/apps/web
COPY apps/web/package.json apps/web/package-lock.json ./
RUN npm ci
COPY knowledge/ /build/knowledge/
COPY apps/web/ ./
RUN npm run build

FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PLAYWRIGHT_BROWSERS_PATH=/ms-playwright

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends libglib2.0-0 libgl1 libgomp1 \
    && rm -rf /var/lib/apt/lists/*

COPY requirements-api.txt ./
RUN pip install --no-cache-dir -r requirements-api.txt \
    && python -m playwright install --with-deps chromium

COPY apps/ ./apps/
COPY knowledge/ ./knowledge/
COPY locales/ ./locales/
COPY ml/ ./ml/
COPY alembic.ini ./alembic.ini
COPY alembic/ ./alembic/
COPY --from=web-build /build/apps/web/dist ./apps/web/dist

RUN mkdir -p /app/apps/api/uploads /app/apps/api/tts_cache /app/apps/api/reports_out

EXPOSE 10000
CMD ["sh", "-c", "uvicorn apps.api.main:app --host 0.0.0.0 --port ${PORT:-10000}"]
