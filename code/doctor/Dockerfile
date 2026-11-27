# syntax=docker/dockerfile:1
#
# MetaDatarr — "doctor" agent container
# --------------------------------------
# AI/automation sidecar with Docker + codebase access for building,
# inspecting, and editing the MetaDatarr stack.

FROM docker:27-cli AS base

# Add compose plugin + jq for JSON processing
RUN apk add --no-cache docker-compose-plugin jq curl

WORKDIR /codebase

# Default shell for ad-hoc commands
ENTRYPOINT ["sh", "-c"]
CMD ["echo 'doctor container ready. use docker compose -f /codebase/MetaDatarr/code/docker-compose.yml ...' && tail -f /dev/null"]
