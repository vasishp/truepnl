# syntax=docker/dockerfile:1.7
# Unified Google Cloud Run image: serves Next.js 15 UI on 0.0.0.0:$PORT (default 8080)
# and proxies /api/v1/* to the local FastAPI BFF + Quant + SHA-256 Archive engine on 127.0.0.1:8081.

FROM node:22-bookworm-slim AS web-deps
WORKDIR /repo/apps/web
COPY apps/web/package.json apps/web/package-lock.json ./
RUN npm ci

FROM node:22-bookworm-slim AS web-builder
WORKDIR /repo
COPY --from=web-deps /repo/apps/web/node_modules ./apps/web/node_modules
COPY packages/contracts/ts ./packages/contracts/ts
COPY apps/web ./apps/web

ENV NEXT_TELEMETRY_DISABLED=1 \
    NODE_ENV=production \
    NEXT_STANDALONE=1 \
    NEXT_PUBLIC_TRUEPNL_ENV=local \
    NEXT_PUBLIC_API_BASE_URL="" \
    INTERNAL_API_UPSTREAM="http://127.0.0.1:8081"

RUN mkdir -p apps/web/public && npm --prefix apps/web run build

FROM python:3.12-slim-bookworm AS py-builder
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /build
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

RUN pip install --upgrade pip setuptools wheel && \
    pip install \
      "pydantic>=2.7" \
      "fastapi>=0.111" \
      "uvicorn>=0.30" \
      "httpx>=0.27" \
      "cryptography>=42.0" \
      "google-genai"

FROM python:3.12-slim-bookworm AS runtime
RUN apt-get update && \
    apt-get install -y --no-install-recommends bash curl ca-certificates libstdc++6 && \
    rm -rf /var/lib/apt/lists/* && \
    groupadd --system --gid 10001 nonroot && \
    useradd --system --uid 10001 --gid nonroot --no-create-home nonroot

COPY --from=web-builder /usr/local/bin/node /usr/local/bin/node
COPY --from=py-builder /opt/venv /opt/venv

WORKDIR /app

# Backend packages & seeded historical fixtures
COPY --chown=nonroot:nonroot packages/contracts /app/packages/contracts
COPY --chown=nonroot:nonroot packages/quant_engine /app/packages/quant_engine
COPY --chown=nonroot:nonroot packages/parser_fsm /app/packages/parser_fsm
COPY --chown=nonroot:nonroot packages/telegram_archive /app/packages/telegram_archive
COPY --chown=nonroot:nonroot services/api /app/services/api

# Next.js standalone bundle (handle both monorepo-nested and flat standalone layouts)
COPY --from=web-builder --chown=nonroot:nonroot /repo/apps/web/.next/standalone /app/web
COPY --from=web-builder --chown=nonroot:nonroot /repo/apps/web/.next/static /app/web/apps/web/.next/static
COPY --from=web-builder --chown=nonroot:nonroot /repo/apps/web/public /app/web/apps/web/public
RUN if [ ! -d "/app/web/apps/web" ]; then \
      mkdir -p /app/web/.next && \
      cp -r /app/web/apps/web/.next/static /app/web/.next/static 2>/dev/null || true; \
    fi

COPY --chown=nonroot:nonroot scripts/cloudrun_entrypoint.sh /app/cloudrun_entrypoint.sh
RUN chmod +x /app/cloudrun_entrypoint.sh

ENV PATH="/opt/venv/bin:/usr/local/bin:$PATH" \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    NODE_ENV=production \
    NEXT_TELEMETRY_DISABLED=1 \
    NEXT_STANDALONE=1 \
    PYTHONPATH="/app/packages/contracts/py:/app/packages/quant_engine:/app/packages/parser_fsm:/app/packages/telegram_archive:/app/services/api" \
    TRUEPNL_SEEDS_DIR="/app/packages/contracts/seeds" \
    TRUEPNL_ENV="local" \
    INTERNAL_API_UPSTREAM="http://127.0.0.1:8081" \
    PORT="8080"

EXPOSE 8080
USER nonroot

CMD ["/app/cloudrun_entrypoint.sh"]
