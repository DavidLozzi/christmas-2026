import json

import pytest
import websockets

from app.soloist import Soloist, parse_playback
from app.spotify import SpotifyError

PLAYBACK = {
    "type": "playback_state",
    "status": "playing",
    "item": {
        "uri": "spotify:track:1",
        "entity_type": "track",
        "decorations": {
            "identity": {"name": "Jingle Bell Rock"},
            "creators": [{"entity": {"decorations": {"identity": {"name": "Bobby Helms"}}}}],
            "visual_identity": {"cover": [{"size": "default", "url": "https://img/x.jpg"}]},
        },
    },
    "context": {"uri": "spotify:playlist:abc"},
    "volume": 65,
    "is_active": True,
    "options": {"shuffle": True, "repeat": "context"},
}


async def fake_server(logged_in=True, is_active=False):
    received: list[dict] = []

    async def handler(ws):
        await ws.send(json.dumps({"type": "auth_state", "logged_in": logged_in, "is_active": is_active,
                                  "device_name": "Christmas Lights"}))
        async for raw in ws:
            msg = json.loads(raw)
            received.append(msg)
            if not logged_in:
                await ws.send(json.dumps({"type": "error", "message": "command requires authentication"}))
            elif msg["command"] == "get_state":
                await ws.send(json.dumps(PLAYBACK))
            else:
                await ws.send(json.dumps({"type": "command_result", "command": msg["command"]}))

    server = await websockets.serve(handler, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    return server, f"127.0.0.1:{port}", received


def test_parse_playback():
    st = parse_playback(PLAYBACK, "Christmas Lights")
    assert st["is_playing"] and st["track"] == "Jingle Bell Rock"
    assert st["artist"] == "Bobby Helms" and st["album_art"] == "https://img/x.jpg"
    assert st["device"] == "Christmas Lights" and st["repeat"] == "context"


async def test_play_playlist_activates_and_loops():
    server, addr, received = await fake_server(is_active=False)
    try:
        s = Soloist(addr)
        await s.play("spotify:playlist:abc")
        assert [m["command"] for m in received] == [
            "activate", "play", "set_shuffle", "set_repeat_track", "set_repeat_context"]
        assert received[1]["uri"] == "spotify:playlist:abc"
        assert received[4]["enabled"] is True
        assert (await s.state())["track"] == "Jingle Bell Rock"
        assert s.logged_in()
    finally:
        server.close()


async def test_not_paired_raises_helpful_error():
    server, addr, _ = await fake_server(logged_in=False)
    try:
        s = Soloist(addr)
        with pytest.raises(SpotifyError, match="pick 'Christmas Lights'"):
            await s.pause()
        await s.refresh()
        assert not s.logged_in()
    finally:
        server.close()


async def test_unreachable():
    s = Soloist("127.0.0.1:1")
    with pytest.raises(SpotifyError, match="Can't reach"):
        await s.pause()
    await s.refresh()  # never raises
    assert not s.logged_in()


async def test_activate_only_when_inactive():
    server, addr, received = await fake_server(is_active=False)
    try:
        s = Soloist(addr)
        await s.refresh()
        await s.activate()
        assert [m["command"] for m in received] == ["activate"]
    finally:
        server.close()
