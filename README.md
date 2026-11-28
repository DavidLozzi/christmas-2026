# Christmas 2026 🎄

A web page on the Raspberry Pi that:

- connects several Bluetooth speakers at once (tested with **1V6 Light Show hub** and **BCG JBL Flip 5**),
- plays your Spotify (Premium) to **all** connected speakers together,
- answers the existing dev-mode **Alexa** skill ("start the show", pause, play, volume).

```
 phone/laptop ──LAN──► nginx :80 ──► FastAPI :8000 ──► bluetoothctl (pair/connect)
                                         │            └► pactl (PipeWire combined sink "xmas_all")
                                         └► Spotify Web API ──► librespot "Christmas Lights" ──► xmas_all ──► 🔊🔊
 Alexa ──► ngrok ──► nginx 127.0.0.1:8081 (only /all_is_bright, /spotify/callback) ──► FastAPI
```

The control page is LAN-only. ngrok exposes only the Alexa endpoint and the Spotify login callback.

## Develop on a laptop

```sh
uv sync
uv run pytest
XMAS_MOCK=true SPEAKERS="1V6 Light Show hub,BCG JBL Flip 5" uv run uvicorn app.main:app --reload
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

`install.sh` is safe to re-run. It installs packages, librespot (from raspotify), uv and the Python deps, the nginx site, and three systemd units: `christmas`, `librespot-xmas` and `ngrok-xmas`. It also disables the old `mystartup.service`.

Later updates: `./deploy/update.sh`, which pulls, syncs deps and restarts.

### 1. Spotify setup (once)

1. Go to <https://developer.spotify.com/dashboard> and create an app. Pick **Web API**.
2. Add the redirect URI `https://<your-ngrok-domain>/spotify/callback`. Spotify rejects plain-http LAN addresses, which is why the callback goes through ngrok.
3. Put the Client ID and Client Secret in `.env`. Set `CHRISTMAS_PLAYLIST` to one of **your** playlists (`spotify:playlist:<id>`).
4. Run `sudo systemctl restart christmas`.
5. **Wake up librespot once.** On a phone on the same wifi, open Spotify, tap the devices icon and pick **Christmas Lights**. librespot caches the login, so after that the web page can find it by itself.
6. On the control page, click **Log in to Spotify**. ngrok's free tier shows a "you are about to visit" page first; click *Visit Site*.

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
journalctl -u librespot-xmas -f       # Spotify receiver
journalctl -u ngrok-xmas -f           # tunnel
pactl list short sinks                # expect bluez_output.* and xmas_all
bluetoothctl devices Connected
```

- **"Spotify device 'Christmas Lights' not found"**: redo step 5 of the Spotify setup, and check `journalctl -u librespot-xmas`.
- **No sound but Spotify says playing**: press **Re-route** (`POST /api/speakers/reroute`), or check that `xmas_all` is in `pactl list short sinks`.
- **pactl "Connection refused"**: the desktop user session must be logged in. The Pi auto-logs in to the desktop by default.
