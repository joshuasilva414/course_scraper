#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

ROOT="$(cd "$(dirname "$0")" && pwd)"
export PLAYWRIGHT_BROWSERS_PATH="${PLAYWRIGHT_BROWSERS_PATH:-$ROOT/.playwright-browsers}"
cd "$ROOT"

if ! compgen -G "$PLAYWRIGHT_BROWSERS_PATH/chromium-"* >/dev/null 2>&1; then
  echo "Installing Playwright Chromium (one-time)..."
  uv run --with playwright playwright install chromium
fi

exec uv run scrape_courses.py "$@"
