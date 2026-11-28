#!/usr/bin/env bash
# Build (or refresh) the local Soloist image from Spotify's official download.
# Soloist builds expire 90 days after their build date, so re-run this every month or two
# (deploy/update.sh does it for you), then: sudo systemctl restart soloist-xmas
set -euo pipefail
cd "$(dirname "$0")"
case "$(uname -m)" in
  aarch64) arch=arm64 ;;
  armv7l) arch=arm32 ;;
  x86_64) arch=x86_64 ;;
  *) echo "Unsupported arch $(uname -m)" >&2; exit 1 ;;
esac
podman build --pull=newer --no-cache --build-arg SOLOIST_ARCH="$arch" -t localhost/soloist:latest -f Containerfile .
podman run --rm localhost/soloist:latest --version
podman image prune -f >/dev/null
