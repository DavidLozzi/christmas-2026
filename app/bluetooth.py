"""Bluetooth speaker control via bluetoothctl."""

from __future__ import annotations

import asyncio
import re
from dataclasses import asdict, dataclass

from app.shell import Result, Runner, run

MAC_RE = re.compile(r"([0-9A-F]{2}(?::[0-9A-F]{2}){5})", re.I)


@dataclass
class Device:
    mac: str
    name: str
    paired: bool = False
    trusted: bool = False
    connected: bool = False

    def to_dict(self) -> dict:
        return asdict(self)


def parse_devices(output: str) -> list[tuple[str, str]]:
    """Parse `bluetoothctl devices` lines: 'Device AA:BB:CC:DD:EE:FF Name'."""
    found = []
    for line in output.splitlines():
        m = re.match(r"^\s*Device\s+([0-9A-F:]{17})\s+(.*)$", line.strip(), re.I)
        if m:
            found.append((m.group(1).upper(), m.group(2).strip()))
    return found


def parse_info(mac: str, output: str) -> Device | None:
    """Parse `bluetoothctl info MAC`."""
    if "not available" in output or not re.search(rf"Device\s+{re.escape(mac)}", output, re.I):
        return None
    fields: dict[str, str] = {}
    for line in output.splitlines():
        m = re.match(r"^\s+([A-Za-z]+):\s*(.*)$", line)
        if m and m.group(1) not in fields:
            fields[m.group(1)] = m.group(2).strip()
    yes = lambda k: fields.get(k, "no").lower() == "yes"  # noqa: E731
    return Device(
        mac=mac.upper(),
        name=fields.get("Name") or fields.get("Alias") or mac,
        paired=yes("Paired"),
        trusted=yes("Trusted"),
        connected=yes("Connected"),
    )


class Bluetooth:
    def __init__(self, runner: Runner = run):
        self._run = runner
        self._lock = asyncio.Lock()

    async def _ctl(self, *args: str, timeout: float = 20.0) -> Result:
        return await self._run("bluetoothctl", *args, timeout=timeout)

    async def power_on(self) -> Result:
        return await self._ctl("power", "on")

    async def devices(self) -> list[Device]:
        res = await self._ctl("devices")
        out = []
        for mac, _name in parse_devices(res.out):
            info = await self.info(mac)
            if info:
                out.append(info)
        return out

    async def info(self, mac: str) -> Device | None:
        res = await self._ctl("info", mac)
        return parse_info(mac, res.out)

    async def scan(self, seconds: int = 10) -> list[Device]:
        """Discover nearby devices. Speakers must be in pairing mode."""
        async with self._lock:
            await self.power_on()
            await self._ctl("--timeout", str(seconds), "scan", "on", timeout=seconds + 10)
        return await self.devices()

    async def find(self, name: str) -> Device | None:
        for d in await self.devices():
            if d.name.strip().lower() == name.strip().lower():
                return d
        return None

    async def connect(self, mac: str) -> tuple[bool, str]:
        """Pair (if needed), trust, and connect one device."""
        async with self._lock:
            await self.power_on()
            dev = await self.info(mac)
            if dev and dev.connected:
                return True, f"{dev.name} already connected"
            if dev is None or not dev.paired:
                res = await self._ctl("pair", mac, timeout=30)
                if not res.ok and "AlreadyExists" not in res.out:
                    return False, f"Pair failed for {mac}: {_last(res.out)}"
            await self._ctl("trust", mac)
            res = await self._ctl("connect", mac, timeout=30)
            dev = await self.info(mac)
            if dev and dev.connected:
                return True, f"Connected {dev.name}"
            return False, f"Connect failed for {mac}: {_last(res.out)}"

    async def disconnect(self, mac: str) -> tuple[bool, str]:
        async with self._lock:
            res = await self._ctl("disconnect", mac)
        return res.ok, f"Disconnected {mac}" if res.ok else _last(res.out)

    async def connect_all(self, names: list[str], scan_seconds: int = 10) -> list[str]:
        """Connect every configured speaker by name, scanning if any are unknown."""
        log = []
        known = {d.name.lower(): d for d in await self.devices()}
        if any(n.lower() not in known for n in names):
            log.append("Scanning for speakers…")
            known = {d.name.lower(): d for d in await self.scan(scan_seconds)}
        for name in names:
            dev = known.get(name.lower())
            if not dev:
                log.append(f"{name}: not found (is it on and in pairing mode?)")
                continue
            ok, msg = await self.connect(dev.mac)
            log.append(msg)
        return log


def _last(text: str) -> str:
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    return lines[-1] if lines else "no output"
