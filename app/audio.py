"""PipeWire (pipewire-pulse) audio routing: one combined sink feeding every BT speaker."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass

from app.shell import Runner, run

BLUEZ_SINK_RE = re.compile(r"^bluez_output\.([0-9A-F]{2}(?:_[0-9A-F]{2}){5})", re.I)


@dataclass
class Sink:
    id: str
    name: str
    state: str = ""

    @property
    def mac(self) -> str | None:
        m = BLUEZ_SINK_RE.match(self.name)
        return m.group(1).replace("_", ":").upper() if m else None

    def to_dict(self) -> dict:
        return {**asdict(self), "mac": self.mac}


def parse_sinks(output: str) -> list[Sink]:
    """Parse `pactl list short sinks`: id<TAB>name<TAB>driver<TAB>format<TAB>state."""
    sinks = []
    for line in output.splitlines():
        parts = line.split("\t")
        if len(parts) >= 2 and parts[0].strip().isdigit():
            sinks.append(Sink(parts[0].strip(), parts[1].strip(), parts[-1].strip() if len(parts) >= 5 else ""))
    return sinks


def parse_combine_modules(output: str, sink_name: str) -> list[str]:
    """Module ids of module-combine-sink instances that own sink_name."""
    ids = []
    for line in output.splitlines():
        parts = line.split("\t")
        if len(parts) >= 3 and parts[1] == "module-combine-sink" and f"sink_name={sink_name}" in parts[2]:
            ids.append(parts[0].strip())
    return ids


def parse_volume(output: str) -> int | None:
    """First percentage in `pactl get-sink-volume` output."""
    m = re.search(r"(\d+)%", output)
    return int(m.group(1)) if m else None


def combine_args(sink_name: str, slaves: list[str]) -> list[str]:
    return [
        "pactl",
        "load-module",
        "module-combine-sink",
        f"sink_name={sink_name}",
        f"slaves={','.join(slaves)}",
        "sink_properties=device.description=Christmas_All_Speakers",
    ]


class Audio:
    def __init__(self, combined_sink: str = "xmas_all", runner: Runner = run):
        self.combined = combined_sink
        self._run = runner

    async def sinks(self) -> list[Sink]:
        res = await self._run("pactl", "list", "short", "sinks")
        return parse_sinks(res.out)

    async def bluetooth_sinks(self) -> list[Sink]:
        return [s for s in await self.sinks() if s.mac]

    async def rebuild(self) -> list[str]:
        """Recreate the combined sink over all connected BT sinks and make it default."""
        mods = await self._run("pactl", "list", "short", "modules")
        for mod_id in parse_combine_modules(mods.out, self.combined):
            await self._run("pactl", "unload-module", mod_id)
        slaves = [s.name for s in await self.bluetooth_sinks()]
        if not slaves:
            return []
        await self._run(*combine_args(self.combined, slaves))
        await self._run("pactl", "set-default-sink", self.combined)
        return slaves

    async def combined_exists(self) -> bool:
        return any(s.name == self.combined for s in await self.sinks())

    async def get_volume(self, sink: str | None = None) -> int | None:
        res = await self._run("pactl", "get-sink-volume", sink or self.combined)
        return parse_volume(res.out) if res.ok else None

    async def set_volume(self, percent: int, sink: str | None = None) -> int:
        percent = max(0, min(100, int(percent)))
        await self._run("pactl", "set-sink-volume", sink or self.combined, f"{percent}%")
        return percent

    async def sink_for_mac(self, mac: str) -> str | None:
        for s in await self.bluetooth_sinks():
            if s.mac == mac.upper():
                return s.name
        return None
