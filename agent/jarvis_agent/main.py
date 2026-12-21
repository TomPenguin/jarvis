"""Runs the 司令塔: microphone → Haru (/v1/dialogue) and Haas (/v1/realtime); transcripts → brain → "say" → Haru."""

from __future__ import annotations

import argparse
import asyncio
import logging
from pathlib import Path

import websockets

from . import protocol
from .audio import Microphone, Player
from .brain import Brain
from .conductor import Conductor
from .config import load, load_card
from .tools import build_toolbox

log = logging.getLogger("jarvis")


async def run(config_path: Path) -> None:
    cfg = load(config_path)
    card = load_card(cfg)
    tools = build_toolbox(cfg.web_search)
    log.info("web_search: %s", "on" if cfg.web_search.enabled else "off")
    brain = Brain(cfg.brain, tools)
    base = cfg.speech.url.rstrip("/")
    loop = asyncio.get_running_loop()

    async with (
        websockets.connect(base + "/v1/dialogue", max_size=None) as dialogue,
        websockets.connect(base + "/v1/realtime", max_size=None) as realtime,
    ):
        send_lock = asyncio.Lock()

        async def send_dialogue(message: str) -> None:
            async with send_lock:
                await dialogue.send(message)

        conductor = Conductor(brain, send_dialogue, cfg.asr, cfg.brain)
        await dialogue.send(protocol.dialogue_start(card, cfg.speech.voice, cfg.speech.max_seconds))
        await realtime.send(protocol.session_update(cfg.asr.model, card.get("language", "ja"), cfg.asr.silence_duration_ms))

        with Player(cfg.audio.output_device) as player, Microphone(loop, cfg.audio.input_device) as mic:

            async def pump_mic() -> None:
                while True:
                    block = await mic.queue.get()
                    await send_dialogue(block)
                    await realtime.send(protocol.audio_append(block))

            async def read_dialogue() -> None:
                async for message in dialogue:
                    if isinstance(message, bytes):
                        player.play(message)
                        continue
                    ev = protocol.parse_dialogue(message)
                    if ev.type == "text":
                        conductor.on_haru_text(ev.text, ev.forced)
                    elif ev.type == "started":
                        log.info("Haru started (%d Hz, %d samples a frame). Talk with headphones on.", ev.sample_rate, ev.frame_samples)
                    elif ev.type == "error":
                        raise RuntimeError("dialogue: " + ev.error)
                    elif ev.type == "end":
                        return

            async def read_realtime() -> None:
                async for message in realtime:
                    ev = protocol.parse_realtime(message)
                    if ev.type == "conversation.item.input_audio_transcription.completed":
                        await conductor.on_transcript(ev.transcript)
                    elif ev.error:
                        log.warning("realtime: %s", ev.error)

            tasks = [asyncio.create_task(c()) for c in (pump_mic, read_dialogue, read_realtime)]
            try:
                done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
                for t in done:
                    t.result()
            finally:
                for t in tasks:
                    t.cancel()
                await conductor.cancel()
                try:
                    await dialogue.send(protocol.hang_up())
                except Exception:
                    pass


def main() -> None:
    parser = argparse.ArgumentParser(description="Jarvis orchestrator")
    parser.add_argument("--config", default=str(Path(__file__).resolve().parent.parent / "config.toml"))
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args()
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO, format="%(asctime)s %(name)s %(message)s", datefmt="%H:%M:%S")
    try:
        asyncio.run(run(Path(args.config)))
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
