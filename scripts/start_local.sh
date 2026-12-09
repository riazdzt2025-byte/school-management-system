#!/usr/bin/env bash
# Start the school system on the office computer (Linux/macOS) for the school's
# own Wi-Fi/LAN — internet not required. See docs/OFFLINE_LOCAL_SERVER_BN.md.
#
#   ./scripts/start_local.sh            # start on port 8000
#   PORT=8080 ./scripts/start_local.sh  # another port
#
# First time on this computer? Run `python manage.py offline_setup` once.
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

PY="${PYTHON:-$REPO_ROOT/.venv/bin/python}"
if [ ! -x "$PY" ]; then
    PY="$(command -v python3 || command -v python)"
fi

if [ ! -f .env ]; then
    echo "No .env found. Run this once first:"
    echo "    \"$PY\" manage.py offline_setup"
    exit 1
fi

# Keep the date/clock logic on Dhaka time even if the OS clock is set oddly.
export TZ="${TZ:-Asia/Dhaka}"

exec "$PY" manage.py serve_local --port "${PORT:-8000}"
