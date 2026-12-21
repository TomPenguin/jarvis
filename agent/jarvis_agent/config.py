"""One TOML file holds every setting; missing keys take the defaults of config.toml's shape."""

from __future__ import annotations

import json
import tomllib
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class SpeechConfig:
    url: str = "ws://127.0.0.1:8080"
    max_seconds: int = 600
    voice: str = "jarvis"
    card: str = "character-card.json"


@dataclass
class AsrConfig:
    model: str = "haas-ja-v1.5"
    silence_duration_ms: int = 500
    min_chars: int = 2
    ignore: list[str] = field(default_factory=list)


@dataclass
class BrainConfig:
    url: str = "http://127.0.0.1:8081/v1"
    model: str = "qwen3.5-9b"
    temperature: float = 0.6
    max_tokens: int = 400
    history_messages: int = 16
    max_tool_rounds: int = 3
    disable_thinking: bool = True
    tool_filler: str = ""
    system_prompt: str = "あなたは家の執事AI「ジャービス」です。短く丁寧に答えてください。"


@dataclass
class WebSearchConfig:
    enabled: bool = False
    backend: str = "duckduckgo"
    region: str = "jp-jp"
    max_results: int = 4


@dataclass
class AudioConfig:
    input_device: str = ""
    output_device: str = ""


@dataclass
class Config:
    speech: SpeechConfig = field(default_factory=SpeechConfig)
    asr: AsrConfig = field(default_factory=AsrConfig)
    brain: BrainConfig = field(default_factory=BrainConfig)
    web_search: WebSearchConfig = field(default_factory=WebSearchConfig)
    audio: AudioConfig = field(default_factory=AudioConfig)
    #: The folder relative paths (the card) are resolved against.
    root: Path = Path(".")


def _section(cls, data: dict):
    known = {f for f in cls.__dataclass_fields__}
    unknown = set(data) - known
    if unknown:
        raise ValueError(f"unknown keys in [{cls.__name__}]: {sorted(unknown)}")
    return cls(**data)


def load(path: str | Path, root: str | Path | None = None) -> Config:
    path = Path(path)
    with path.open("rb") as f:
        data = tomllib.load(f)
    cfg = Config(
        speech=_section(SpeechConfig, data.get("speech", {})),
        asr=_section(AsrConfig, data.get("asr", {})),
        brain=_section(BrainConfig, data.get("brain", {})),
        web_search=_section(WebSearchConfig, data.get("web_search", {})),
        audio=_section(AudioConfig, data.get("audio", {})),
        root=Path(root) if root else path.resolve().parent.parent,
    )
    cfg.brain.system_prompt = cfg.brain.system_prompt.strip()
    return cfg


def load_card(cfg: Config) -> dict:
    """The character card as /v1/dialogue's start message takes it: persona lines joined, as start-jarvis.ps1 does."""
    card_path = Path(cfg.speech.card)
    if not card_path.is_absolute():
        card_path = cfg.root / card_path
    card = json.loads(card_path.read_text(encoding="utf-8"))
    persona = card.get("persona", "")
    if isinstance(persona, list):
        persona = "".join(persona)
    out = {k: card[k] for k in ("language", "name", "gender", "backchannel", "other_name", "relationship", "situation") if card.get(k)}
    if persona:
        out["persona"] = persona
    return out
