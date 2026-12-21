"""The 司令塔 proper, without audio or sockets: decides when to ask the brain and feeds its sentences to Haru."""

from __future__ import annotations

import asyncio
import logging
import re
from typing import Awaitable, Callable

from . import protocol
from .brain import Brain
from .config import AsrConfig, BrainConfig
from .sentences import SentenceSplitter

log = logging.getLogger(__name__)

Send = Callable[[str], Awaitable[None]]

_PUNCT = re.compile(r"[\s、。！？!?…ー〜「」]+")


class Conductor:
    def __init__(self, brain: Brain, send_dialogue: Send, asr: AsrConfig, brain_cfg: BrainConfig):
        self.brain = brain
        self.send = send_dialogue
        self.asr = asr
        self.brain_cfg = brain_cfg
        self.history: list[dict] = []
        self._haru_text = ""
        self._task: asyncio.Task | None = None

    # ------------------------------------------------------------ what Haru and the user said

    def on_haru_text(self, text: str, forced: bool) -> None:
        """Every text event of /v1/dialogue. Only the brain's words (forced) are remembered: what Haru makes up on
        its own (a phone call it imagined, say) would otherwise reach the brain as something Jarvis really said."""
        if forced:
            self._haru_text += text

    def _flush_haru(self) -> None:
        said = re.sub(r"\s+", " ", self._haru_text).strip()
        self._haru_text = ""
        if said:
            self._remember({"role": "assistant", "content": said})

    def _remember(self, message: dict) -> None:
        self.history.append(message)
        excess = len(self.history) - self.brain_cfg.history_messages
        if excess > 0:
            del self.history[:excess]
        # A history starts with the user, as chat templates expect.
        while self.history and self.history[0]["role"] != "user":
            self.history.pop(0)

    def is_substantive(self, transcript: str) -> bool:
        core = _PUNCT.sub("", transcript)
        if len(core) < self.asr.min_chars:
            return False
        return core not in {_PUNCT.sub("", w) for w in self.asr.ignore}

    async def on_transcript(self, transcript: str) -> None:
        """A completed user utterance."""
        transcript = transcript.strip()
        log.info("user: %s", transcript)
        if not self.is_substantive(transcript):
            return
        # A new turn: what was said so far is history; the previous answer, if still going, stops.
        self._flush_haru()
        await self.cancel()
        await self.send(protocol.say_cancel())
        history = list(self.history)
        self._remember({"role": "user", "content": transcript})
        self._task = asyncio.create_task(self._answer(history, transcript))

    async def cancel(self) -> None:
        if self._task and not self._task.done():
            self._task.cancel()
            try:
                await self._task
            except (asyncio.CancelledError, Exception):
                pass
        self._task = None

    async def wait(self) -> None:
        if self._task:
            await asyncio.gather(self._task, return_exceptions=True)

    # ------------------------------------------------------------ the answer

    async def _answer(self, history: list[dict], transcript: str) -> None:
        splitter = SentenceSplitter()
        first = True

        async def say(sentence: str) -> None:
            nonlocal first
            # The first sentence replaces whatever was still queued; the rest follow it.
            await self.send(protocol.say(sentence, "replace" if first else "append"))
            log.info("say: %s", sentence)
            first = False

        async def on_text(delta: str) -> None:
            for s in splitter.feed(delta):
                await say(s)

        async def on_tool(name: str) -> None:
            for s in splitter.flush():
                await say(s)
            if first and self.brain_cfg.tool_filler:
                await say(self.brain_cfg.tool_filler)

        try:
            await self.brain.answer(history, transcript, on_text, on_tool)
            for s in splitter.flush():
                await say(s)
        except asyncio.CancelledError:
            raise
        except Exception as e:
            log.error("brain failed: %s", e)
            await say("申し訳ありません。考えがまとまりませんでした。")
