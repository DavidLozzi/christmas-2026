"""Alexa skill endpoint logic. Same request/response shape as the old show_box_lightshow skill."""

from __future__ import annotations

import json
import logging
import time
from typing import Any

from app.controller import Controller

log = logging.getLogger("alexa")

ERROR_MESSAGES = [
    "He's a south pole elf",
    "Bah, humbug",
    "You're a mean one, Mr. Grinch",
    "You'll shoot your eye out, kid",
    "Merry Christmas, ya filthy animal",
    "You smell like beef and cheese",
    "You're an idiot, Charlie Brown",
    "Good afternoon",
]


class VerificationError(Exception):
    pass


def speech(text: str, end: bool = True) -> dict[str, Any]:
    return {
        "version": "1.0",
        "response": {
            "outputSpeech": {"type": "PlainText", "text": text, "playBehavior": "REPLACE_ENQUEUED"},
            "shouldEndSession": end,
        },
    }


def error_speech() -> dict[str, Any]:
    return speech(ERROR_MESSAGES[int(time.time()) % len(ERROR_MESSAGES)])


def _slot(intent: dict, name: str) -> int:
    value = ((intent.get("slots") or {}).get(name) or {}).get("value")
    try:
        return int(value) if value not in (None, "", "?") else 0
    except ValueError:
        return 0


def verify(headers: dict[str, str], body: str, skill_id: str = "") -> None:
    """Check Amazon's signature and timestamp (and optionally the skill id). Raises VerificationError."""
    from ask_sdk_core.serialize import DefaultSerializer
    from ask_sdk_model import RequestEnvelope
    from ask_sdk_webservice_support.verifier import RequestVerifier, TimestampVerifier

    try:
        envelope = DefaultSerializer().deserialize(body, RequestEnvelope)
        RequestVerifier().verify(headers=headers, serialized_request_env=body, deserialized_request_env=envelope)
        TimestampVerifier().verify(headers=headers, serialized_request_env=body, deserialized_request_env=envelope)
    except Exception as e:  # verifier raises its own VerificationException
        raise VerificationError(str(e)) from e
    if skill_id:
        app_id = (json.loads(body).get("context", {}).get("System", {}).get("application", {}) or {}).get(
            "applicationId"
        )
        if app_id != skill_id:
            raise VerificationError("Wrong skill id")


async def handle(payload: dict[str, Any], ctl: Controller) -> dict[str, Any]:
    request = payload.get("request") or {}
    rtype = request.get("type")
    log.info("Alexa %s %s", rtype, (request.get("intent") or {}).get("name"))

    if rtype == "SessionEndedRequest":
        return speech("Goodbye")

    intent = request.get("intent") or {}
    name = intent.get("name", "")
    volume = _slot(intent, "volume")
    amount = _slot(intent, "amount")

    try:
        if name == "LowerVolumeIntent":
            if volume > 0:
                v = await ctl.set_volume(volume)
            elif amount > 0:
                v = await ctl.change_volume(-amount)
            else:
                v = await ctl.change_volume(-10)
            return speech(f"Volume set to {v}")
        if name in ("PauseMusic", "AMAZON.PauseIntent", "AMAZON.StopIntent", "AMAZON.CancelIntent"):
            await ctl.pause()
            return speech("Music paused")
        if name in ("PlayMusic", "AMAZON.ResumeIntent"):
            await ctl.play()
            return speech("Playing music")
        if name == "AMAZON.HelpIntent":
            return speech("Say start the show, pause, play, or set the volume to a number.", end=False)
        # LaunchRequest or any other intent: the whole show
        await ctl.start_show()
        return speech("The magic is on!")
    except Exception:
        log.exception("Alexa handler failed")
        ctl.note("Alexa request failed", "error")
        return error_speech()
