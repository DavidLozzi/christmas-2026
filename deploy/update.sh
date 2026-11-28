#!/usr/bin/env bash
# Pull latest code and restart. Run on the Pi from the repo: ./deploy/update.sh
set -euo pipefail
cd "$(dirname "$0")/.."
git pull --ff-only
UV="$(command -v uv || echo "$HOME/.local/bin/uv")"
"$UV" sync --frozen --no-dev
sudo systemctl restart christmas.service
echo "Updated to $(git log -1 --oneline)"
