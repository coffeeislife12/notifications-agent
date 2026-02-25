#!/usr/bin/env bash
# Run the Notifications Agent (MS Teams)
# Set TEAMS_TEAM_IDS for Graph API mode (reliable). Otherwise uses browser + DOM.
# Set TEAMS_CHANNEL_URL to a specific channel URL, or leave unset.
# Uses uv for fast dependency management when available.

cd "$(dirname "$0")"
[[ -f .env ]] && set -a && source .env && set +a
VENV=".venv"

if command -v uv &>/dev/null; then
  uv sync --no-install-project
  uv run playwright install chromium 2>/dev/null || true
  exec uv run -m notifications_agent
else
  [[ ! -d "$VENV" ]] && python3 -m venv "$VENV"
  source "$VENV/bin/activate"
  pip install -q -r requirements.txt
  playwright install chromium 2>/dev/null || true
  exec python3 -m notifications_agent
fi
