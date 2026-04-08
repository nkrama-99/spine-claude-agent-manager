#!/usr/bin/env bash
# web.sh — One command to start Spine Web.
#
# Builds the base image (if needed), starts the web + api services, and opens the browser.
#
# Usage:
#   ./web.sh              # Start spine-web
#   ./web.sh --reset      # Rebuild everything from scratch
#   ./web.sh --rebuild    # Rebuild images then start
set -euo pipefail

BASE_IMAGE="spine-web-base:latest"
WEB_COMPOSE="docker/docker-compose.yml"
URL="http://localhost:9000"

# ── Handle flags ───────────────────────────────────────────────────────
FORCE_BUILD=false

while [[ "${1:-}" == --* ]]; do
    case "$1" in
        --reset)
            echo "Tearing down spine-web..."
            docker compose -f "${WEB_COMPOSE}" down 2>/dev/null || true
            echo "Removing base image..."
            docker rmi "${BASE_IMAGE}" 2>/dev/null || true
            FORCE_BUILD=true
            shift
            ;;
        --rebuild)
            FORCE_BUILD=true
            shift
            ;;
        *)
            break
            ;;
    esac
done

# ── Build base image if it doesn't exist ───────────────────────────────
if [[ "${FORCE_BUILD}" == "true" ]] || ! docker image inspect "${BASE_IMAGE}" &>/dev/null; then
    echo "Building base image (${BASE_IMAGE})..."
    docker build -f docker/Dockerfile.base -t "${BASE_IMAGE}" .
else
    echo "Base image exists. Skipping build. (Use --rebuild to force)"
fi

# ── Build and start spine-web ──────────────────────────────────────────
echo "Starting spine-web (api + web)..."
if [[ "${FORCE_BUILD}" == "true" ]]; then
    docker compose -f "${WEB_COMPOSE}" up --build -d
else
    docker compose -f "${WEB_COMPOSE}" up -d
fi

# ── Open browser ───────────────────────────────────────────────────────
echo "Spine Web is running at ${URL}"
if command -v open &>/dev/null; then
    open "${URL}"
elif command -v xdg-open &>/dev/null; then
    xdg-open "${URL}"
fi
