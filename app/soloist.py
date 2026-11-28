"""Spotify playback through Spotify Soloist's local WebSocket API.

Soloist is Spotify's official headless Connect client (runs in a container, see
deploy/soloist-xmas.service). It is paired once from a Spotify app; after that the Pi
drives it alone: play a playlist, pause, skip, shuffle, repeat.
Docs: https://developer.spotify.com/documentation/soloist/reference/websocket-api
"""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any

import websockets

from app.spotify import SpotifyError

log = logging.getLogger(__name__)
TIMEOUT = 5.0


def _name(entity: dict | None) -> str:
    return (((entity or {}).get("decorations") or {}).get("identity") or {}).get("name") or ""


def _cover(entity: dict | None) -> str | None:
    covers = (((entity or {}).get("decorations") or {}).get("visual_identity") or {}).get("cover") or []
    by_size = {c.get("size"): c.get("url") for c in covers if c.get("url")}
    return by_size.get("default") or by_size.get("large") or next(iter(by_size.values()), None)


def parse_playback(pb: dict[str, Any], device_name: str) -> dict[str, Any]:
    item = pb.get("item") or {}
    deco = item.get("decorations") or {}
    artists = [_name(c.get("entity") if "entity" in c else c) for c in deco.get("creators") or []]
    album = (deco.get("parent") or {}).get("entity")
    return {
        "is_playing": pb.get("status") in ("playing", "buffering"),
        "track": _name(item) or None,
        "artist": ", ".join(a for a in artists if a),
        "album_art": _cover(item) or _cover(album),
        "device": device_name if pb.get("is_active") else None,
        "volume": pb.get("volume"),
        "context": (pb.get("context") or {}).get("uri"),
        "shuffle": (pb.get("options") or {}).get("shuffle"),
        "repeat": (pb.get("options") or {}).get("repeat"),
    }


class Soloist:
    configured = True

    def __init__(self, ws_addr: str, device_name: str = "Christmas Lights"):
        self.url = ws_addr if ws_addr.startswith("ws") else f"ws://{ws_addr}"
        self.device_name = device_name
        self._auth: dict[str, Any] = {}

    # ---- connection helpers ---------------------------------------------------
    async def _recv(self, ws, want: set[str], timeout: float = TIMEOUT) -> dict[str, Any]:
        async def loop():
            while True:
                msg = json.loads(await ws.recv())
                if msg.get("type") == "auth_state":
                    self._auth = msg
                if msg.get("type") == "error":
                    raise SpotifyError(f"Soloist: {msg.get('message')}")
                if msg.get("type") in want:
                    return msg

        return await asyncio.wait_for(loop(), timeout)

    async def _connect(self):
        try:
            ws = await websockets.connect(self.url, open_timeout=3, close_timeout=1)
        except (OSError, asyncio.TimeoutError, websockets.WebSocketException) as e:
            self._auth = {}
            raise SpotifyError(
                "Can't reach Spotify Soloist. Check `systemctl status soloist-xmas`."
            ) from e
        await self._recv(ws, {"auth_state"})
        return ws

    async def _commands(self, *cmds: dict[str, Any]) -> None:
        ws = await self._connect()
        try:
            if not self._auth.get("logged_in"):
                raise SpotifyError(
                    f"Soloist isn't paired yet. In the Spotify app on this wifi, pick '{self.device_name}' once."
                )
            for cmd in cmds:
                await ws.send(json.dumps({"type": "command", **cmd}))
                await self._recv(ws, {"command_result"})
        except asyncio.TimeoutError as e:
            raise SpotifyError("Soloist didn't answer in time") from e
        finally:
            await ws.close()

    # ---- interface used by Controller ------------------------------------------
    async def refresh(self) -> None:
        try:
            ws = await self._connect()
            await ws.close()
        except SpotifyError:
            pass

    def logged_in(self) -> bool:
        return bool(self._auth.get("logged_in"))

    def login_url(self) -> str:
        raise SpotifyError(
            f"No login needed here. In the Spotify app on this wifi, pick '{self.device_name}' once to pair it."
        )

    def handle_callback(self, code: str, state: str | None) -> None:
        raise SpotifyError("Not used with Soloist")

    async def state(self) -> dict[str, Any]:
        ws = await self._connect()
        try:
            await ws.send(json.dumps({"type": "command", "command": "get_state"}))
            pb = await self._recv(ws, {"playback_state"})
        except asyncio.TimeoutError as e:
            raise SpotifyError("Soloist didn't answer in time") from e
        finally:
            await ws.close()
        return parse_playback(pb, self.device_name)

    def _activate(self) -> list[dict[str, Any]]:
        return [] if self._auth.get("is_active") else [{"command": "activate"}]

    async def play(self, uri: str | None = None) -> None:
        await self.refresh()
        if uri:
            # A show plays the whole playlist on a loop, shuffled.
            await self._commands(
                *self._activate(),
                {"command": "play", "uri": uri},
                {"command": "set_shuffle", "enabled": True},
                {"command": "set_repeat_track", "enabled": False},
                {"command": "set_repeat_context", "enabled": True},
            )
        else:
            await self._commands(*self._activate(), {"command": "play"})

    async def activate(self) -> None:
        """Become the active Connect device (shows as connected in Spotify apps)."""
        if not self._auth.get("is_active"):
            await self._commands({"command": "activate"})

    async def set_shuffle(self, enabled: bool) -> None:
        await self._commands({"command": "set_shuffle", "enabled": bool(enabled)})

    async def pause(self) -> None:
        await self._commands({"command": "pause"})

    async def next(self) -> None:
        await self._commands({"command": "skip_next"})

    async def previous(self) -> None:
        await self._commands({"command": "skip_prev"})

    async def transfer(self) -> None:
        await self.refresh()
        await self._commands({"command": "activate"}, {"command": "play"})
