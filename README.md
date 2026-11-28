# Christmas 2026 🎄

A web page on the Raspberry Pi that:

- connects several Bluetooth speakers at once (tested with **1V6 Light Show hub** and **JBL Flip 5**),
- plays your Spotify (Premium) to **all** connected speakers together,
- answers the existing dev-mode **Alexa** skill ("start the show", pause, play, volume).

```
 phone/laptop ──LAN──► nginx :80 ──► FastAPI :8000 ──► bluetoothctl (pair/connect)
                                         │            └► pactl (PipeWire combined sink "xmas_all")
                                         └► Soloist WebSocket ──► Spotify Soloist "Christmas Lights" ──► xmas_all ──► 🔊🔊
 Alexa ──► ngrok ──► nginx 127.0.0.1:8081 (only /all_is_bright, /spotify/callback) ──► FastAPI
```

The control page is LAN-only. ngrok exposes only the Alexa endpoint and the Spotify login callback.

## Develop on a laptop

```sh
uv sync
uv run pytest
XMAS_MOCK=true SPEAKERS="1V6 Light Show hub,JBL Flip 5" uv run uvicorn app.main:app --reload
# open http://127.0.0.1:8000
```

Mock mode fakes Bluetooth, audio and Spotify, so the whole UI works without hardware.

## Install on the Pi

```sh
cd ~/git
git clone https://github.com/DavidLozzi/christmas-2026.git   # or git pull inside it
cd christmas-2026
./deploy/install.sh        # first run creates .env; fill it in, then run again
```

`install.sh` is safe to re-run. It installs packages, Spotify Soloist (as a podman image), uv and the Python deps, the nginx site, and three systemd units: `christmas`, `soloist-xmas` and `ngrok-xmas`. It also disables the old `mystartup.service`.

Later updates: `./deploy/update.sh`, which pulls, syncs deps and restarts.

### 1. Spotify setup (once)

Playback uses **Spotify Soloist**, Spotify's official headless Connect client. librespot can no longer get audio keys for many accounts. Soloist needs glibc 2.38+, and Bookworm is older, so it runs in a Debian 13 podman container (`deploy/soloist/`) built from Spotify's own download. The binary is never committed.

1. Create a Soloist API key at <https://developer.spotify.com/dashboard/soloist> (needs Premium). Put it in `.env` as `SOLOIST_API_KEY=...`.
2. Set `CHRISTMAS_PLAYLIST` to one of **your** playlists (`spotify:playlist:<id>`).
3. Run `sudo systemctl restart soloist-xmas christmas`.
4. **Pair once.** In the Spotify app on the same wifi, open the devices list and pick **Christmas Lights**. Soloist stores the session, and from then on the Pi drives it alone through Soloist's local WebSocket API (`SOLOIST_WS`). That covers **Start the show**, Alexa, play/pause/skip, shuffle and looping the playlist.

Soloist builds expire 90 days after they're built. `./deploy/update.sh` rebuilds the image when it's over 30 days old. To rebuild by hand: `./deploy/soloist/build.sh && sudo systemctl restart soloist-xmas`.

### 2. Speakers

Turn each speaker on and put it in **pairing mode**, then press **Connect all**. It scans, pairs, trusts and connects every name in `SPEAKERS`. Once paired, later connects don't need pairing mode.

Each connect or disconnect rebuilds the PipeWire combined sink `xmas_all` and makes it the default output. You'll find per-speaker volume on each speaker row, and the master volume at the top.

Expect a little echo between speakers, since Bluetooth latency differs per device. The Pi 4's built-in Bluetooth can stutter with two A2DP streams plus wifi. If it does, a cheap USB Bluetooth 5 dongle usually fixes it.

### 3. Alexa

The skill keeps its endpoint, `https://<your-ngrok-domain>/all_is_bright`. Set `NGROK_DOMAIN` in `.env` to the reserved domain the skill already uses, and the skill needs no changes.

| Say | Does |
| --- | --- |
| open the skill / any other intent | connect speakers, set volume, play `CHRISTMAS_PLAYLIST` |
| `PlayMusic` | resume |
| `PauseMusic` | pause |
| `LowerVolumeIntent` with `volume` | set volume to N |
| `LowerVolumeIntent` with `amount` | lower by N (default 10) |

Requests are checked against Amazon's signature and timestamp (`ALEXA_VERIFY=true`). Set `ALEXA_SKILL_ID` to also reject other skills.

## Troubleshooting

```sh
journalctl -u christmas -f            # app
journalctl -u soloist-xmas -f         # Spotify receiver (Soloist)
journalctl -u ngrok-xmas -f           # tunnel
pactl list short sinks                # expect bluez_output.* and xmas_all
bluetoothctl devices Connected
```

- **"Spotify device 'Christmas Lights' not found"**: redo step 4 of the Spotify setup (pair), and check `journalctl -u soloist-xmas`.
- **No sound but Spotify says playing**: press **Re-route** (`POST /api/speakers/reroute`), or check that `xmas_all` is in `pactl list short sinks`.
- **pactl "Connection refused"**: the desktop user session must be logged in. The Pi auto-logs in to the desktop by default.
