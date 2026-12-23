#!/bin/sh
# Signal setup (Linux). Checks for uv, then runs the setup CLI in tools/setup.
# Windows-only tools are shown but can't be picked. A bare ./setup.sh opens the setup window
# (needs Node.js and a Chromium browser), else falls back to the terminal setup.
# Usage: ./setup.sh [tool|step tool step|tour|status|--no-ui]
set -e
if ! command -v uv >/dev/null 2>&1; then
    echo "Signal needs uv first: curl -LsSf https://astral.sh/uv/install.sh | sh"
    exit 1
fi
cd "$(dirname "$0")"
# The first run is silent for a while (uv may fetch Python and build the venv), so say so.
echo "Getting setup ready (first run takes a minute)..."
# --no-sync would make an empty venv, so build it here when setup's entry point is missing
# (also repairs a half-built venv). set -e stops on a failed sync.
[ -x tools/setup/.venv/bin/setup ] || uv sync --project tools/setup --frozen --quiet
exec uv run --project tools/setup --frozen --no-sync --quiet setup "$@"
