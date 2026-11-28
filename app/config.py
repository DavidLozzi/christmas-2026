"""Settings loaded from environment / .env."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")


def _bool(value: str | None, default: bool = False) -> bool:
    if value is None or value == "":
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _list(value: str | None) -> list[str]:
    return [v.strip() for v in (value or "").split(",") if v.strip()]


def _playlists(value: str | None) -> list[tuple[str, str]]:
    out = []
    for item in (value or "").split(";"):
        if "=" in item:
            name, uri = item.split("=", 1)
            if name.strip() and uri.strip():
                out.append((name.strip(), uri.strip()))
    return out


@dataclass(frozen=True)
class Settings:
    mock: bool = False
    speakers: list[str] = field(default_factory=list)
    combined_sink: str = "xmas_all"
    default_volume: int = 70
    spotify_client_id: str = ""
    spotify_client_secret: str = ""
    spotify_redirect_uri: str = ""
    spotify_device_name: str = "Christmas Lights"
    # Spotify Soloist WebSocket (host:port). When set, playback goes through Soloist.
    soloist_ws: str = ""
    christmas_playlist: str = ""
    playlists: list[tuple[str, str]] = field(default_factory=list)
    spotify_token_path: Path = Path("~/.config/christmas-2026/spotify_token.json")
    alexa_verify: bool = True
    alexa_skill_id: str = ""

    @property
    def spotify_configured(self) -> bool:
        return bool(self.spotify_client_id and self.spotify_client_secret and self.spotify_redirect_uri)


def load_settings() -> Settings:
    env = os.environ.get
    return Settings(
        mock=_bool(env("XMAS_MOCK")),
        speakers=_list(env("SPEAKERS")),
        combined_sink=env("COMBINED_SINK") or "xmas_all",
        default_volume=int(env("DEFAULT_VOLUME") or 70),
        spotify_client_id=env("SPOTIFY_CLIENT_ID") or "",
        spotify_client_secret=env("SPOTIFY_CLIENT_SECRET") or "",
        spotify_redirect_uri=env("SPOTIFY_REDIRECT_URI") or "",
        spotify_device_name=env("SPOTIFY_DEVICE_NAME") or "Christmas Lights",
        soloist_ws=env("SOLOIST_WS") or "",
        christmas_playlist=env("CHRISTMAS_PLAYLIST") or "",
        playlists=_playlists(env("PLAYLISTS")),
        spotify_token_path=Path(
            env("SPOTIFY_TOKEN_PATH") or "~/.config/christmas-2026/spotify_token.json"
        ).expanduser(),
        alexa_verify=_bool(env("ALEXA_VERIFY"), default=True),
        alexa_skill_id=env("ALEXA_SKILL_ID") or "",
    )
