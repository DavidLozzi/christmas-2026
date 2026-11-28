"""FastAPI app: control UI + JSON API + Alexa endpoint."""

from __future__ import annotations

import asyncio
import json
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app import alexa
from app.config import Settings, load_settings
from app.controller import Controller
from app.spotify import SpotifyError

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
STATIC = Path(__file__).parent / "static"


class Volume(BaseModel):
    percent: int = Field(ge=0, le=100)


class Mac(BaseModel):
    mac: str


class Play(BaseModel):
    uri: str | None = None


class Shuffle(BaseModel):
    enabled: bool = True


def build_controller(settings: Settings) -> Controller:
    if settings.mock:
        from app.mock import MockAudio, MockBluetooth, MockSpotify

        bt = MockBluetooth(settings.speakers)
        return Controller(settings, bt, MockAudio(bt, settings.combined_sink), MockSpotify())
    from app.audio import Audio
    from app.bluetooth import Bluetooth
    if settings.soloist_ws:
        from app.soloist import Soloist

        player = Soloist(settings.soloist_ws, settings.spotify_device_name)
    else:
        from app.spotify import Spotify

        player = Spotify(settings)
    return Controller(settings, Bluetooth(), Audio(settings.combined_sink), player)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or load_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.ctl = build_controller(settings)
        app.state.ctl.note("Server started" + (" (mock mode)" if settings.mock else ""))
        upkeep = asyncio.create_task(app.state.ctl.keep_alive())
        yield
        upkeep.cancel()

    app = FastAPI(title="Christmas 2026", lifespan=lifespan)
    app.mount("/static", StaticFiles(directory=STATIC), name="static")

    def ctl(request: Request) -> Controller:
        return request.app.state.ctl

    async def guarded(request: Request, coro):
        try:
            result = await coro
        except (SpotifyError, ValueError) as e:
            ctl(request).note(str(e), "error")
            raise HTTPException(400, str(e)) from e
        return {"ok": True, "result": result, "state": await ctl(request).state()}

    @app.get("/", response_class=HTMLResponse)
    async def index():
        return (STATIC / "index.html").read_text()

    @app.get("/api/state")
    async def state(request: Request):
        return await ctl(request).state()

    # speakers
    @app.post("/api/speakers/scan")
    async def scan(request: Request):
        return await guarded(request, ctl(request).scan())

    @app.post("/api/speakers/connect-all")
    async def connect_all(request: Request):
        return await guarded(request, ctl(request).connect_all())

    @app.post("/api/speakers/connect")
    async def connect(body: Mac, request: Request):
        return await guarded(request, ctl(request).connect(body.mac))

    @app.post("/api/speakers/disconnect")
    async def disconnect(body: Mac, request: Request):
        return await guarded(request, ctl(request).disconnect(body.mac))

    @app.post("/api/speakers/reroute")
    async def reroute(request: Request):
        return await guarded(request, ctl(request).reroute())

    @app.post("/api/speakers/{mac}/volume")
    async def speaker_volume(mac: str, body: Volume, request: Request):
        return await guarded(request, ctl(request).speaker_volume(mac, body.percent))

    @app.post("/api/volume")
    async def volume(body: Volume, request: Request):
        return await guarded(request, ctl(request).set_volume(body.percent))

    # spotify
    @app.get("/api/spotify/login")
    async def spotify_login(request: Request):
        try:
            return RedirectResponse(ctl(request).spotify.login_url())
        except SpotifyError as e:
            raise HTTPException(400, str(e)) from e

    @app.get("/spotify/callback", response_class=HTMLResponse)
    async def spotify_callback(request: Request, code: str = "", state: str | None = None, error: str = ""):
        if error or not code:
            return HTMLResponse(f"<h2>Spotify login failed: {error or 'no code'}</h2>", status_code=400)
        try:
            ctl(request).spotify.handle_callback(code, state)
        except SpotifyError as e:
            return HTMLResponse(f"<h2>{e}</h2>", status_code=400)
        ctl(request).note("Spotify connected")
        return "<h2>🎄 Spotify connected. Close this tab and go back to the control page.</h2>"

    @app.post("/api/spotify/play")
    async def play(body: Play, request: Request):
        return await guarded(request, ctl(request).play(body.uri))

    @app.post("/api/spotify/pause")
    async def pause(request: Request):
        return await guarded(request, ctl(request).pause())

    @app.post("/api/spotify/shuffle")
    async def shuffle(body: Shuffle, request: Request):
        return await guarded(request, ctl(request).set_shuffle(body.enabled))

    @app.post("/api/spotify/next")
    async def next_track(request: Request):
        return await guarded(request, ctl(request).spotify.next())

    @app.post("/api/spotify/previous")
    async def previous(request: Request):
        return await guarded(request, ctl(request).spotify.previous())

    @app.post("/api/spotify/transfer")
    async def transfer(request: Request):
        return await guarded(request, ctl(request).spotify.transfer())

    @app.post("/api/show/start")
    async def start_show(request: Request):
        return await guarded(request, ctl(request).start_show())

    # alexa (same path the existing dev skill already calls)
    @app.post("/all_is_bright")
    async def all_is_bright(request: Request):
        body = (await request.body()).decode()
        if settings.alexa_verify:
            try:
                alexa.verify(dict(request.headers), body, settings.alexa_skill_id)
            except alexa.VerificationError as e:
                logging.getLogger("alexa").warning("Rejected request: %s", e)
                return JSONResponse({"error": "verification failed"}, status_code=400)
        try:
            payload = json.loads(body)
        except json.JSONDecodeError:
            return JSONResponse({"error": "bad json"}, status_code=400)
        return await alexa.handle(payload, ctl(request))

    return app


app = create_app()
