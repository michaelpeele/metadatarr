# Multi-stage build: Frontend build + Backend + Nginx reverse proxy
FROM node:20-alpine AS frontend-build

WORKDIR /frontend

# Copy frontend package files
COPY frontend/package*.json ./
RUN npm ci

# Copy frontend source and build
COPY frontend/ ./
RUN npm run build

# Python backend stage
FROM python:3.11-slim AS backend

ARG METADATARR_UID=10001
ARG METADATARR_GID=10001

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

WORKDIR /app

# Install system dependencies and create the deterministic runtime user
RUN apt-get update && apt-get install -y --no-install-recommends \
    nginx \
    curl \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --gid ${METADATARR_GID} metadatarr \
    && useradd --uid ${METADATARR_UID} --gid ${METADATARR_GID} --no-create-home --shell /usr/sbin/nologin metadatarr

# Copy backend requirements and install
COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

# Copy backend source
COPY --chown=${METADATARR_UID}:${METADATARR_GID} backend/app ./app

# Copy frontend build from previous stage
COPY --chown=${METADATARR_UID}:${METADATARR_GID} --from=frontend-build /frontend/dist /var/www/html

# Configure nginx
COPY nginx.conf /etc/nginx/nginx.conf

# Create and own only the paths writable at runtime
RUN mkdir -p /data/db /data/image_cache /data/plugins /tmp \
    /var/cache/nginx/client_temp \
    /var/cache/nginx/proxy_temp \
    /var/cache/nginx/fastcgi_temp \
    /var/cache/nginx/uwsgi_temp \
    /var/cache/nginx/scgi_temp \
    && chown -R ${METADATARR_UID}:${METADATARR_GID} /data /tmp /var/cache/nginx

# Expose ports (bound to tailscale sidecar network)
EXPOSE 5252 5253

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD curl -f http://127.0.0.1:5252/health || exit 1

# Start script
COPY --chown=${METADATARR_UID}:${METADATARR_GID} docker-entrypoint.sh /docker-entrypoint.sh
RUN chmod +x /docker-entrypoint.sh

USER ${METADATARR_UID}:${METADATARR_GID}

ENTRYPOINT ["/docker-entrypoint.sh"]
