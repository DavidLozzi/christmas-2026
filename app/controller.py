"""Ties speakers, audio routing and Spotify together. Used by the web API and Alexa."""

from __future__ import annotations

import asyncio
import logging
import time
from collections import deque
from typing import Any

from app.config import Settings
from app.spotify import SpotifyError

log = logging.getLogger(__name__)


class Controller:
    def __init__(self, settings: Settings, bluetooth, audio, spotify):
        self.s = settings
        self.bt = bluetooth
        self.audio = audio
        self.spotify = spotify
        self.log: deque[dict] = deque(maxlen=50)
        self._routed: set[str] | None = None
        self._activated = False

    def note(self, msg: str, level: str = "info") -> None:
        self.log.appendleft({"t": time.strftime("%H:%M:%S"), "msg": msg, "level": level})

    # ---- speakers -------------------------------------------------------------
    async def connect_all(self) -> list[str]:
        msgs = await self.bt.connect_all(self.s.speakers)
        for m in msgs:
            self.note(m)
        await self.reroute()
        return msgs

    async def connect(self, mac: str) -> str:
        ok, msg = await self.bt.connect(mac)
        self.note(msg, "info" if ok else "error")
        await self.reroute()
        return msg

    async def disconnect(self, mac: str) -> str:
        ok, msg = await self.bt.disconnect(mac)
        self.note(msg, "info" if ok else "error")
        await self.reroute()
        return msg

    async def scan(self) -> list[dict]:
        self.note("Scanning for Bluetooth devices…")
        devs = await self.bt.scan()
        self.note(f"Found {len(devs)} device(s)")
        return [d.to_dict() for d in devs]

    async def reroute(self) -> list[str]:
        slaves = await self.audio.rebuild()
        self._routed = set(slaves)
        if slaves:
            self.note(f"Audio routed to {len(slaves)} speaker(s)")
        else:
            self.note("No Bluetooth speakers connected; audio not routed", "warn")
        return slaves

    async def speaker_volume(self, mac: str, percent: int) -> int:
        sink = await self.audio.sink_for_mac(mac)
        if not sink:
            raise ValueError(f"No audio sink for {mac}; is it connected?")
        return await self.audio.set_volume(percent, sink)

    # ---- volume ---------------------------------------------------------------
    async def get_volume(self) -> int | None:
        return await self.audio.get_volume()

    async def set_volume(self, percent: int) -> int:
        v = await self.audio.set_volume(percent)
        self.note(f"Volume {v}%")
        return v

    async def change_volume(self, delta: int) -> int:
        current = await self.get_volume() or self.s.default_volume
        return await self.set_volume(current + delta)

    # ---- music ----------------------------------------------------------------
    async def play(self, uri: str | None = None) -> None:
        await self.spotify.play(uri)
        self.note(f"Playing {uri or '(resume)'}")

    async def pause(self) -> None:
        await self.spotify.pause()
        self.note("Paused")

    async def set_shuffle(self, enabled: bool) -> None:
        await self.spotify.set_shuffle(enabled)
        self.note(f"Shuffle {'on' if enabled else 'off'}")

    async def start_show(self) -> None:
        """Connect speakers, route audio, set volume, play the Christmas playlist."""
        self.note("Starting the show 🎄")
        await self.connect_all()
        await self.set_volume(self.s.default_volume)
        await self.play(self.s.christmas_playlist or None)

    # ---- background upkeep (no phone or button press needed) --------------------
    async def tick(self) -> None:
        """Re-route audio when the set of connected BT speakers changes; after boot, make the
        Spotify receiver the active Connect device once so it is ready to be driven remotely."""
        current = {s.name for s in await self.audio.bluetooth_sinks()}
        if current != self._routed and (current or self._routed):
            if current:
                self.note("Speakers changed; re-routing audio")
            await self.reroute()
        if not self._activated and hasattr(self.spotify, "activate"):
            if hasattr(self.spotify, "refresh"):
                await self.spotify.refresh()
            if self.spotify.logged_in():
                await self.spotify.activate()
                await self.spotify.set_shuffle(True)  # shuffle is always on by default
                self._activated = True
                self.note(f"Spotify ready on '{self.s.spotify_device_name}'")

    async def keep_alive(self, interval: float = 15.0) -> None:
        while True:
            try:
                await self.tick()
            except Exception as e:  # never let upkeep kill the server
                log.warning("upkeep failed: %s", e)
            await asyncio.sleep(interval)

    # ---- state ----------------------------------------------------------------
    async def state(self) -> dict[str, Any]:
        devices = await self.bt.devices()
        wanted = {n.lower() for n in self.s.speakers}
        speakers = []
        for d in devices:
            item = d.to_dict()
            item["target"] = d.name.lower() in wanted
            item["volume"] = None
            if d.connected:
                sink = await self.audio.sink_for_mac(d.mac)
                item["volume"] = await self.audio.get_volume(sink) if sink else None
            speakers.append(item)
        for name in self.s.speakers:
            if not any(sp["name"].lower() == name.lower() for sp in speakers):
                speakers.append({"mac": None, "name": name, "paired": False, "trusted": False,
                                 "connected": False, "target": True, "volume": None})
        speakers.sort(key=lambda x: (not x["target"], x["name"].lower()))

        spotify: dict[str, Any] = {"configured": self.spotify.configured, "logged_in": False,
                                   "pair_only": hasattr(self.spotify, "refresh"),
                                   "device_name": self.s.spotify_device_name}
        if self.spotify.configured:
            if hasattr(self.spotify, "refresh"):
                await self.spotify.refresh()
            spotify["logged_in"] = self.spotify.logged_in()
            if spotify["logged_in"]:
                try:
                    spotify.update(await self.spotify.state())
                except SpotifyError as e:
                    spotify["error"] = str(e)
        return {
            "mock": self.s.mock,
            "speakers": speakers,
            "combined": await self.audio.combined_exists(),
            "volume": await self.get_volume(),
            "spotify": spotify,
            "playlists": [{"name": n, "uri": u} for n, u in self.s.playlists],
            "christmas_playlist": self.s.christmas_playlist,
            "log": list(self.log),
        }
