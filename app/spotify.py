"""Spotify Web API control of the librespot Connect device on the Pi."""

from __future__ import annotations

import asyncio
import secrets
from typing import Any

import spotipy
from spotipy.cache_handler import CacheFileHandler
from spotipy.oauth2 import SpotifyOAuth

from app.config import Settings

SCOPES = "user-read-playback-state user-modify-playback-state user-read-currently-playing"


class SpotifyError(Exception):
    pass


class Spotify:
    def __init__(self, settings: Settings):
        self.s = settings
        self._states: set[str] = set()
        self._oauth: SpotifyOAuth | None = None
        if settings.spotify_configured:
            settings.spotify_token_path.parent.mkdir(parents=True, exist_ok=True)
            self._oauth = SpotifyOAuth(
                client_id=settings.spotify_client_id,
                client_secret=settings.spotify_client_secret,
                redirect_uri=settings.spotify_redirect_uri,
                scope=SCOPES,
                cache_handler=CacheFileHandler(cache_path=str(settings.spotify_token_path)),
                open_browser=False,
            )

    # ---- auth -------------------------------------------------------------
    @property
    def configured(self) -> bool:
        return self._oauth is not None

    def logged_in(self) -> bool:
        return bool(self._oauth and self._oauth.validate_token(self._oauth.cache_handler.get_cached_token()))

    def login_url(self) -> str:
        if not self._oauth:
            raise SpotifyError("Spotify is not configured. Set SPOTIFY_CLIENT_ID/SECRET in .env")
        state = secrets.token_urlsafe(16)
        self._states.add(state)
        return self._oauth.get_authorize_url(state=state)

    def handle_callback(self, code: str, state: str | None) -> None:
        if not self._oauth:
            raise SpotifyError("Spotify is not configured")
        if not state or state not in self._states:
            raise SpotifyError("Login link expired or invalid. Start again from the control page.")
        self._states.discard(state)
        self._oauth.get_access_token(code, as_dict=False, check_cache=False)

    def _client(self) -> spotipy.Spotify:
        if not self.logged_in():
            raise SpotifyError("Not logged in to Spotify")
        return spotipy.Spotify(auth_manager=self._oauth, requests_timeout=10)

    # ---- playback (sync, run in a thread) -----------------------------------
    def _device_id(self, sp: spotipy.Spotify) -> str:
        for d in sp.devices().get("devices", []):
            if d.get("name", "").lower() == self.s.spotify_device_name.lower():
                return d["id"]
        raise SpotifyError(
            f"Spotify device '{self.s.spotify_device_name}' not found. Is librespot running? "
            "First time: pick it once from the Spotify app on this wifi."
        )

    def _state(self) -> dict[str, Any]:
        sp = self._client()
        pb = sp.current_playback() or {}
        item = pb.get("item") or {}
        images = (item.get("album") or {}).get("images") or []
        return {
            "is_playing": bool(pb.get("is_playing")),
            "track": item.get("name"),
            "artist": ", ".join(a["name"] for a in item.get("artists", [])),
            "album_art": images[0]["url"] if images else None,
            "device": (pb.get("device") or {}).get("name"),
            "volume": (pb.get("device") or {}).get("volume_percent"),
        }

    def _play(self, uri: str | None) -> None:
        sp = self._client()
        dev = self._device_id(sp)
        if uri:
            kind = uri.split(":")[1] if uri.count(":") >= 2 else ""
            if kind == "track":
                sp.start_playback(device_id=dev, uris=[uri])
            else:
                sp.start_playback(device_id=dev, context_uri=uri)
            try:
                sp.shuffle(True, device_id=dev)
            except spotipy.SpotifyException:
                pass
        else:
            sp.transfer_playback(dev, force_play=True)

    def _call(self, name: str, *args: Any) -> None:
        sp = self._client()
        getattr(sp, name)(*args, device_id=self._device_id(sp))

    async def _thread(self, fn, *args):
        try:
            return await asyncio.to_thread(fn, *args)
        except spotipy.SpotifyException as e:
            raise SpotifyError(e.msg if hasattr(e, "msg") else str(e)) from e

    async def state(self) -> dict[str, Any]:
        return await self._thread(self._state)

    async def play(self, uri: str | None = None) -> None:
        await self._thread(self._play, uri)

    async def set_shuffle(self, enabled: bool) -> None:
        await self._thread(lambda: self._client().shuffle(bool(enabled), device_id=self._device_id(self._client())))

    async def pause(self) -> None:
        await self._thread(self._call, "pause_playback")

    async def next(self) -> None:
        await self._thread(self._call, "next_track")

    async def previous(self) -> None:
        await self._thread(self._call, "previous_track")

    async def transfer(self) -> None:
        await self._thread(self._play, None)
