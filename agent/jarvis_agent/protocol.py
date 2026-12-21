"""The messages of speech.cpp's /v1/dialogue (with the jarvis "say" patch) and /v1/realtime, built and read."""

from __future__ import annotations

import base64
import json
from dataclasses import dataclass

SAMPLE_RATE = 24000


# ---------------------------------------------------------------- /v1/dialogue


def dialogue_start(card: dict, voice: str | None, max_seconds: int, sample_rate: int = SAMPLE_RATE) -> str:
    msg = {"type": "start", "sample_rate": sample_rate, "max_seconds": max_seconds, **card}
    if voice:
        msg["voice"] = voice
    return json.dumps(msg, ensure_ascii=False)


def say(text: str, mode: str = "append") -> str:
    if mode not in ("append", "replace"):
        raise ValueError(f"mode is append or replace, not {mode!r}")
    return json.dumps({"type": "say", "text": text, "mode": mode}, ensure_ascii=False)


def say_cancel() -> str:
    return json.dumps({"type": "say_cancel"})


def hang_up() -> str:
    return json.dumps({"type": "hang_up"})


@dataclass
class DialogueEvent:
    type: str
    text: str = ""
    forced: bool = False
    error: str = ""
    sample_rate: int = 0
    frame_samples: int = 0


def parse_dialogue(message: str) -> DialogueEvent:
    data = json.loads(message)
    t = data.get("type", "")
    if t == "text":
        return DialogueEvent(t, text=data.get("text", ""), forced=bool(data.get("forced", False)))
    if t == "started":
        return DialogueEvent(t, sample_rate=int(data.get("sample_rate", 0)), frame_samples=int(data.get("frame_samples", 0)))
    if t == "error":
        err = data.get("error") or {}
        return DialogueEvent(t, error=err.get("message", json.dumps(err, ensure_ascii=False)))
    return DialogueEvent(t)


# ---------------------------------------------------------------- /v1/realtime


def session_update(model: str, language: str = "ja", silence_duration_ms: int = 500) -> str:
    return json.dumps(
        {
            "type": "session.update",
            "session": {
                "type": "transcription",
                "audio": {
                    "input": {
                        "format": {"type": "audio/pcm", "rate": SAMPLE_RATE},
                        "transcription": {"model": model, "language": language},
                        "turn_detection": {"type": "server_vad", "silence_duration_ms": silence_duration_ms},
                    }
                },
            },
        }
    )


def audio_append(pcm16: bytes) -> str:
    return json.dumps({"type": "input_audio_buffer.append", "audio": base64.b64encode(pcm16).decode("ascii")})


@dataclass
class RealtimeEvent:
    type: str
    transcript: str = ""
    delta: str = ""
    error: str = ""


def parse_realtime(message: str) -> RealtimeEvent:
    data = json.loads(message)
    t = data.get("type", "")
    if t == "conversation.item.input_audio_transcription.completed":
        return RealtimeEvent(t, transcript=data.get("transcript", ""))
    if t == "conversation.item.input_audio_transcription.delta":
        return RealtimeEvent(t, delta=data.get("delta", ""))
    if t in ("error", "conversation.item.input_audio_transcription.failed"):
        err = data.get("error") or {}
        return RealtimeEvent(t, error=err.get("message", ""))
    return RealtimeEvent(t)
