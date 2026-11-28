#!/usr/bin/env bash
# One-time (and re-runnable) setup on the Raspberry Pi. Run as your normal user from the repo:
#   ./deploy/install.sh
set -euo pipefail

APPDIR="$(cd "$(dirname "$0")/.." && pwd)"
USER_NAME="$(id -un)"
USER_UID="$(id -u)"
HOME_DIR="$HOME"
say() { printf '\n\033[1;32m==> %s\033[0m\n' "$*"; }

say "System packages"
sudo apt-get update -qq
sudo apt-get install -y -qq bluez pulseaudio-utils nginx curl podman uidmap slirp4netns

say "Spotify Soloist (official Connect client, in a Debian 13 container)"
# librespot no longer gets audio keys for many accounts; Soloist is Spotify's own client.
# It needs glibc >= 2.38, newer than Bookworm, hence the container.
sudo systemctl disable --now librespot-xmas.service raspotify.service 2>/dev/null || true
if ! podman image exists localhost/soloist:latest; then
  ./deploy/soloist/build.sh
fi

say "Python env (uv)"
if ! command -v uv >/dev/null && [ ! -x "$HOME_DIR/.local/bin/uv" ]; then
  curl -LsSf https://astral.sh/uv/install.sh | sh
fi
UV="$(command -v uv || echo "$HOME_DIR/.local/bin/uv")"
cd "$APPDIR"
"$UV" sync --frozen --no-dev

if [ ! -f .env ]; then
  cp .env.example .env
  say "Created .env from .env.example. Edit it (Spotify keys, playlist) then re-run or restart."
fi

say "Bluetooth on"
sudo systemctl enable --now bluetooth
bluetoothctl power on >/dev/null || true

say "nginx"
sudo cp deploy/nginx-christmas.conf /etc/nginx/sites-available/christmas
sudo ln -sf /etc/nginx/sites-available/christmas /etc/nginx/sites-enabled/christmas
sudo rm -f /etc/nginx/sites-enabled/default   # old site stays in sites-available
sudo nginx -t
sudo systemctl reload nginx

say "systemd units"
for unit in christmas soloist-xmas ngrok-xmas; do
  sed -e "s|@USER@|$USER_NAME|g" -e "s|@UID@|$USER_UID|g" \
      -e "s|@APPDIR@|$APPDIR|g" -e "s|@HOME@|$HOME_DIR|g" \
      "deploy/$unit.service" | sudo tee "/etc/systemd/system/$unit.service" >/dev/null
done
# The old show_box startup unit points at a moved folder; retire it.
sudo systemctl disable --now mystartup.service 2>/dev/null || true
sudo systemctl daemon-reload
sudo systemctl enable --now christmas.service soloist-xmas.service ngrok-xmas.service
sudo systemctl restart christmas.service soloist-xmas.service ngrok-xmas.service

say "Done"
systemctl --no-pager --lines=0 status christmas soloist-xmas ngrok-xmas || true
if ! grep -q '^SOLOIST_API_KEY=.' .env; then
  echo
  echo "Next: create a Soloist API key at https://developer.spotify.com/dashboard/soloist,"
  echo "put it in .env as SOLOIST_API_KEY=..., then: sudo systemctl restart soloist-xmas"
fi
echo
echo "Control page: http://$(hostname -I | awk '{print $1}')/"
