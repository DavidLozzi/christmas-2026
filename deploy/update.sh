#!/usr/bin/env bash
# Pull latest code and restart. Run on the Pi from the repo: ./deploy/update.sh
set -euo pipefail
cd "$(dirname "$0")/.."
git pull --ff-only
UV="$(command -v uv || echo "$HOME/.local/bin/uv")"
"$UV" sync --frozen --no-dev
# Soloist builds expire after 90 days: rebuild the image when it is over 30 days old.
created="$(podman image inspect localhost/soloist:latest --format '{{.Created.Unix}}' 2>/dev/null || echo 0)"
if [ $(( $(date +%s) - created )) -gt $(( 30 * 86400 )) ]; then
  ./deploy/soloist/build.sh
  sudo systemctl restart soloist-xmas.service
fi
sudo systemctl restart christmas.service
echo "Updated to $(git log -1 --oneline)"
