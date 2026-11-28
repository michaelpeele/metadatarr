# Multi-stage Dockerfile (Node build → Python + nginx) — implementation plan

Status: draft — implementation plan.
Plan item: Add explicit plan coverage for multi-stage Dockerfile (Node build → Python + nginx).

## Goal
Capture the existing multi-stage container build — Node frontend build followed by a Python backend runtime with nginx — as an explicit, linked plan (sprint:roadmap-reconciliation). This is a documentation-only change: no source, config, dependency, build output, image, or container state is modified.

## Requirements
- `code/Dockerfile` build stage is named `frontend-build` and uses `node:20-alpine`: `WORKDIR /frontend`, `COPY frontend/package*.json ./`, `RUN npm ci`, `COPY frontend/ ./`, and `RUN npm run build`; `code/frontend/package.json` defines `build` as `vite build`, and the stage produces `/frontend/dist`.
- Runtime stage is named `backend` and uses `python:3.11-slim`. There is no separate nginx runtime stage: nginx is installed with `apt-get` alongside `curl` in the Python runtime image, and an `nginx` system user is ensured via the `id -u nginx` check with `useradd --system --no-create-home --shell /usr/sbin/nologin nginx`.
- Runtime copies `backend/requirements.txt` and runs `pip install --no-cache-dir -r requirements.txt`; under `WORKDIR /app`, `COPY backend/app ./app` places the backend source in the `/app` working directory.
- Runtime copies the built frontend with `COPY --from=frontend-build /frontend/dist /var/www/html` and installs `nginx.conf` with `COPY nginx.conf /etc/nginx/nginx.conf`.
- Runtime creates `/data/db`, `/data/image_cache`, and `/var/log/metadatarr` with `mkdir -p`.
- Runtime exposes ports `5252` (API) and `5253` (UI).
- Healthcheck is `curl -f http://127.0.0.1:5252/health` with `--interval=30s --timeout=10s --start-period=5s --retries=3`.
- Entrypoint is `/docker-entrypoint.sh`: it starts nginx in the background, `cd /app`, then `exec uvicorn app.main:app --host 127.0.0.1 --port 8000`.
- `code/nginx.conf` declares `user nginx;` and configures two servers: port `5252` proxies all requests (`location /`) to `http://127.0.0.1:8000`; port `5253` serves root `/var/www/html`, proxies `/api/` to `http://127.0.0.1:5252/`, uses SPA fallback `try_files $uri $uri/ /index.html;`, caches static assets with `expires 1y` and `Cache-Control "public, immutable"`, and sets `Cache-Control "no-cache, no-store, must-revalidate"` with `expires 0` on `/index.html`.
- `.github/workflows/docker-publish.yml` builds with `context: code` for `code/Dockerfile` and targets the GHCR image `ghcr.io/michaelpeele/metadatarr` (per-architecture push-by-digest plus merged multi-arch manifest).
- `code/.dockerignore` excludes `frontend/node_modules`, `backend/venv`, Python bytecode (`**/__pycache__`, `**/*.pyc`, `**/*.pyo`), secrets (`.env`, `.env.example`), `.git`/`.gitignore`, `*.md`, editor directories, dev/test scripts, and runtime data (`tailscale-data`, `data`).

## File map
- `code/Dockerfile` — `frontend-build` and `backend` stages, dependency install, artifact copies, directories, exposed ports, healthcheck, and entrypoint.
- `code/docker-entrypoint.sh` — nginx background start, `cd /app`, and uvicorn exec.
- `code/nginx.conf` — port `5252` API proxy and port `5253` static/API/SPA routing with cache rules.
- `code/frontend/package.json` — `build` script `vite build`.
- `code/backend/requirements.txt` — Python requirements installed in the runtime stage.
- `code/.dockerignore` — build-context exclusions.
- `code/DOCKER.md` — single-container nginx + uvicorn architecture and API/UI port documentation.
- `.github/workflows/docker-publish.yml` — build context, Dockerfile, and GHCR image target.

## Acceptance criteria
- [ ] `frontend-build` uses `node:20-alpine`, `WORKDIR /frontend`, `npm ci`, `npm run build` (`vite build`), and produces `/frontend/dist`.
- [ ] Runtime stage `backend` uses `python:3.11-slim` with nginx and curl installed via `apt-get`, without a separate nginx stage, and ensures an `nginx` system user.
- [ ] Runtime installs `backend/requirements.txt` with `pip install --no-cache-dir -r requirements.txt`, copies `backend/app` into `/app`, copies `/frontend/dist` to `/var/www/html`, installs `/etc/nginx/nginx.conf`, and creates `/data/db`, `/data/image_cache`, and `/var/log/metadatarr`.
- [ ] Ports `5252` (API) and `5253` (UI) are exposed; healthcheck uses `curl -f http://127.0.0.1:5252/health` with interval `30s`, timeout `10s`, start period `5s`, and `3` retries.
- [ ] Entrypoint `/docker-entrypoint.sh` starts nginx in the background, changes to `/app`, and execs `uvicorn app.main:app --host 127.0.0.1 --port 8000`.
- [ ] `nginx.conf` proxies port `5252` to `http://127.0.0.1:8000`, serves `/var/www/html` on port `5253`, proxies `/api/` to `http://127.0.0.1:5252/`, falls back to `/index.html` for SPA routes, caches static assets, and sets no-cache on `/index.html`.
- [ ] Publish workflow builds with `context: code` for `code/Dockerfile` and targets `ghcr.io/michaelpeele/metadatarr`.
- [ ] `.dockerignore` excludes frontend dependencies, backend virtualenv, bytecode, secrets, git metadata, markdown docs, dev scripts, and runtime data.
