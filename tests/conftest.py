import pytest

from app.shell import Result


class FakeRunner:
    """Records commands and replies from a {command-prefix: output} table."""

    def __init__(self, replies: dict[tuple[str, ...], str | Result] | None = None):
        self.replies = replies or {}
        self.calls: list[tuple[str, ...]] = []

    async def __call__(self, *cmd: str, timeout: float = 20.0) -> Result:
        self.calls.append(cmd)
        for prefix in sorted(self.replies, key=len, reverse=True):
            if cmd[: len(prefix)] == prefix:
                r = self.replies[prefix]
                return r if isinstance(r, Result) else Result(0, r)
        return Result(0, "")


@pytest.fixture
def fake_runner():
    return FakeRunner
