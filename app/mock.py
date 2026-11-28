"""In-memory fakes so the app runs on a laptop (XMAS_MOCK=true) and in tests."""

from __future__ import annotations

from typing import Any

from app.bluetooth import Device


class MockBluetooth:
    def __init__(self, names: list[str]):
        self._devs = {
            f"AA:BB:CC:DD:EE:{i:02X}": Device(f"AA:BB:CC:DD:EE:{i:02X}", n) for i, n in enumerate(names, 1)
        }

    async def power_on(self):
        return None

    async def devices(self) -> list[Device]:
        return list(self._devs.values())

    async def info(self, mac: str) -> Device | None:
        return self._devs.get(mac.upper())

    async def scan(self, seconds: int = 10) -> list[Device]:
        return await self.devices()

    async def connect(self, mac: str) -> tuple[bool, str]:
        d = self._devs.get(mac.upper())
        if not d:
            return False, f"{mac} not found"
        d.paired = d.trusted = d.connected = True
        return True, f"Connected {d.name}"

    async def disconnect(self, mac: str) -> tuple[bool, str]:
        d = self._devs.get(mac.upper())
        if d:
            d.connected = False
        return True, f"Disconnected {mac}"

    async def connect_all(self, names: list[str], scan_seconds: int = 10) -> list[str]:
        log = []
        by_name = {d.name.lower(): d for d in self._devs.values()}
        for n in names:
            d = by_name.get(n.lower())
            log.append((await self.connect(d.mac))[1] if d else f"{n}: not found")
        return log


class MockAudio:
    def __init__(self, bt: MockBluetooth, combined_sink: str = "xmas_all"):
        self.combined = combined_sink
        self._bt = bt
        self._vol: dict[str, int] = {combined_sink: 70}
        self._has_combined = False

    def _sink_name(self, mac: str) -> str:
        return f"bluez_output.{mac.replace(':', '_')}.1"

    async def bluetooth_sinks(self) -> list:
        from types import SimpleNamespace

        return [SimpleNamespace(name=self._sink_name(d.mac)) for d in await self._bt.devices() if d.connected]

    async def rebuild(self) -> list[str]:
        slaves = [self._sink_name(d.mac) for d in await self._bt.devices() if d.connected]
        self._has_combined = bool(slaves)
        return slaves

    async def combined_exists(self) -> bool:
        return self._has_combined

    async def get_volume(self, sink: str | None = None) -> int | None:
        return self._vol.get(sink or self.combined, 70)

    async def set_volume(self, percent: int, sink: str | None = None) -> int:
        percent = max(0, min(100, int(percent)))
        self._vol[sink or self.combined] = percent
        return percent

    async def sink_for_mac(self, mac: str) -> str | None:
        d = await self._bt.info(mac)
        return self._sink_name(d.mac) if d and d.connected else None


class MockSpotify:
    configured = True

    def __init__(self, playlist_name: str = "Christmas"):
        self._playing = False
        self.shuffle = True
        self._track = 0
        self._tracks = [
            ("All I Want for Christmas Is You", "Mariah Carey"),
            ("Jingle Bell Rock", "Bobby Helms"),
            ("Rockin' Around the Christmas Tree", "Brenda Lee"),
        ]

    def logged_in(self) -> bool:
        return True

    def login_url(self) -> str:
        return "/"

    def handle_callback(self, code: str, state: str | None) -> None:
        return None

    async def state(self) -> dict[str, Any]:
        name, artist = self._tracks[self._track % len(self._tracks)]
        return {
            "is_playing": self._playing,
            "track": name,
            "artist": artist,
            "album_art": None,
            "device": "Christmas Lights (mock)",
            "volume": None,
            "shuffle": self.shuffle,
        }

    async def play(self, uri: str | None = None) -> None:
        self._playing = True

    async def pause(self) -> None:
        self._playing = False

    async def set_shuffle(self, enabled: bool) -> None:
        self.shuffle = bool(enabled)

    async def next(self) -> None:
        self._track += 1

    async def previous(self) -> None:
        self._track = max(0, self._track - 1)

    async def transfer(self) -> None:
        self._playing = True
