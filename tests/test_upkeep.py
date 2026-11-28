from app.config import Settings
from app.controller import Controller
from app.mock import MockAudio, MockBluetooth, MockSpotify


class ActivatingSpotify(MockSpotify):
    def __init__(self):
        super().__init__()
        self.activations = 0

    async def activate(self):
        self.activations += 1


def make():
    bt = MockBluetooth(["JBL Flip 5"])
    s = Settings(mock=True, speakers=["JBL Flip 5"])
    return Controller(s, bt, MockAudio(bt), ActivatingSpotify()), bt


async def test_tick_reroutes_when_speakers_change_and_activates_once():
    ctl, bt = make()
    await ctl.tick()  # nothing connected yet: no reroute, but Spotify activated once
    assert not await ctl.audio.combined_exists()
    assert ctl.spotify.activations == 1

    mac = (await bt.devices())[0].mac
    await bt.connect(mac)  # speaker reconnects on its own (e.g. after a reboot)
    await ctl.tick()
    assert await ctl.audio.combined_exists()

    await ctl.tick()  # no change: no new reroute, no second activation
    assert ctl.spotify.activations == 1
    assert sum("re-routing" in l["msg"] for l in ctl.log) == 1
