# One container for the whole web app: Next.js serves the pages and passes /api/* to FastAPI.
FROM node:22-slim AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
ENV NEXT_TELEMETRY_DISABLED=1
RUN npm run build

FROM python:3.12-slim
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends \
    tesseract-ocr tesseract-ocr-eng fonts-dejavu-core && rm -rf /var/lib/apt/lists/*
COPY --from=web /usr/local/bin/node /usr/local/bin/node
COPY requirements-web.txt requirements-ocr.txt ./
RUN pip install --no-cache-dir -r requirements-web.txt
COPY config.toml start.sh ./
COPY udyog ./udyog
COPY sample_data ./sample_data
COPY --from=web /web/.next/standalone ./web
COPY --from=web /web/.next/static ./web/.next/static
COPY --from=web /web/public ./web/public
# One thread per library keeps memory low and is faster on a small shared CPU.
ENV PYTHONUNBUFFERED=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 NEXT_TELEMETRY_DISABLED=1 \
    UDYOG_COOKIE_SECURE=true UDYOG_FORECAST_CACHE=/app/sample_forecasts.pkl PORT=10000
# Fit the sample forecasts now, so the samples open quickly on a small host.
RUN python -m udyog.forecast_cache
RUN useradd --create-home appuser && mkdir -p /app/data && chown appuser:appuser /app/data
USER appuser
EXPOSE 10000
CMD ["bash", "start.sh"]
