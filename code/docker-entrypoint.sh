#!/bin/bash
set -e

echo "Starting MetaDatarr..."

# Start nginx in background
nginx

# Start FastAPI backend
cd /app
exec uvicorn app.main:app --host 127.0.0.1 --port 8000
