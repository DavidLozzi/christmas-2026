from app import alexa
from app.config import Settings
from app.controller import Controller
from app.mock import MockAudio, MockBluetooth, MockSpotify


def make_ctl():
    s = Settings(mock=True, speakers=["1V6 Light Show hub", "BCG JBL Flip 5"],
                 christmas_playlist="spotify:playlist:x", default_volume=70)
    bt = MockBluetooth(s.speakers)
    return Controller(s, bt, MockAudio(bt), MockSpotify())


def intent(name, **slots):
    return {"request": {"type": "IntentRequest",
                        "intent": {"name": name, "slots": {k: {"name": k, "value": str(v)} for k, v in slots.items()}}}}


def text(resp):
    return resp["response"]["outputSpeech"]["text"]


async def test_launch_starts_show():
    ctl = make_ctl()
    resp = await alexa.handle({"request": {"type": "LaunchRequest"}}, ctl)
    assert text(resp) == "The magic is on!"
    assert all(d.connected for d in await ctl.bt.devices())
    assert (await ctl.spotify.state())["is_playing"]
    assert await ctl.get_volume() == 70


async def test_pause_and_play():
    ctl = make_ctl()
    assert text(await alexa.handle(intent("PlayMusic"), ctl)) == "Playing music"
    assert text(await alexa.handle(intent("PauseMusic"), ctl)) == "Music paused"
    assert not (await ctl.spotify.state())["is_playing"]


async def test_volume_set_and_lower():
    ctl = make_ctl()
    assert text(await alexa.handle(intent("LowerVolumeIntent", volume=40), ctl)) == "Volume set to 40"
    assert text(await alexa.handle(intent("LowerVolumeIntent", amount=15), ctl)) == "Volume set to 25"


async def test_volume_slots_present_without_values():
    ctl = make_ctl()
    payload = {"request": {"type": "IntentRequest", "intent": {
        "name": "LowerVolumeIntent", "slots": {"volume": {"name": "volume"}, "amount": {"name": "amount"}}}}}
    assert text(await alexa.handle(payload, ctl)) == "Volume set to 60"


async def test_session_ended():
    assert text(await alexa.handle({"request": {"type": "SessionEndedRequest"}}, make_ctl())) == "Goodbye"


async def test_error_returns_fun_message():
    ctl = make_ctl()

    async def boom(uri=None):
        raise RuntimeError("nope")

    ctl.spotify.play = boom
    assert text(await alexa.handle(intent("PlayMusic"), ctl)) in alexa.ERROR_MESSAGES
