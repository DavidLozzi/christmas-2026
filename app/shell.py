"""Run system commands asynchronously."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import Awaitable, Callable


@dataclass
class Result:
    code: int
    out: str

    @property
    def ok(self) -> bool:
        return self.code == 0


Runner = Callable[..., Awaitable[Result]]


async def run(*cmd: str, timeout: float = 20.0) -> Result:
    """Run cmd, return exit code and combined stdout/stderr. Never raises on failure."""
    try:
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
            stdin=asyncio.subprocess.DEVNULL,
        )
    except FileNotFoundError:
        return Result(127, f"{cmd[0]}: command not found")
    try:
        out, _ = await asyncio.wait_for(proc.communicate(), timeout)
    except asyncio.TimeoutError:
        proc.kill()
        await proc.wait()
        return Result(124, f"{' '.join(cmd)}: timed out after {timeout:.0f}s")
    return Result(proc.returncode or 0, out.decode(errors="replace"))
