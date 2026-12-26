# Multi-stage CPU-only Docker image for NIYAM (source-only; no bundled datasets/weights)
FROM node:22-slim AS frontend-build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
RUN NITRO_PRESET=node-server npm run build

FROM python:3.10-slim AS runtime
WORKDIR /app

# Node.js 22 runtime for the standalone Nitro frontend server
RUN apt-get update \
 && apt-get install -y --no-install-recommends libstdc++6 \
 && rm -rf /var/lib/apt/lists/*
COPY --from=frontend-build /usr/local/bin/node /usr/local/bin/node
COPY --from=frontend-build /app/.output /app/.output

COPY backend/requirements.txt backend/constraints.tested-py310.txt ./backend/
RUN pip install --no-cache-dir --upgrade pip \
 && pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu \
 && pip install --no-cache-dir -r backend/requirements.txt

COPY backend ./backend
COPY scripts ./scripts
COPY .env.example ./
RUN mkdir -p storage data/raw data/uploads data/manifests reports

EXPOSE 3000 8000
ENV HOST=0.0.0.0 \
    PORT=3000 \
    NITRO_PORT=3000

CMD ["sh", "-c", "python scripts/bootstrap_install.py --allow-degraded && (python -m uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port 8000 & node .output/server/index.mjs)"]
