#!/bin/sh
set -eu

echo "Starting MetaDatarr..."

# Ensure writable runtime directories exist as the non-root user.
mkdir -p /data/db /data/image_cache \
    /var/cache/nginx/client_temp \
    /var/cache/nginx/proxy_temp \
    /var/cache/nginx/fastcgi_temp \
    /var/cache/nginx/uwsgi_temp \
    /var/cache/nginx/scgi_temp

# Start nginx in background
nginx -g 'daemon off;' &

# Start FastAPI backend
cd /app
exec uvicorn app.main:app --host 127.0.0.1 --port 8000
