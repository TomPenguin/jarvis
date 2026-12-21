"""The brain: a local OpenAI-compatible chat endpoint (llama-server), streamed, with a tool loop."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from typing import AsyncIterator, Awaitable, Callable

import httpx

from .config import BrainConfig
from .tools import Toolbox

log = logging.getLogger(__name__)


@dataclass
class _ToolCall:
    id: str = ""
    name: str = ""
    arguments: str = ""


@dataclass
class _Round:
    content: str = ""
    calls: dict[int, _ToolCall] = field(default_factory=dict)
    finish: str | None = None


async def _sse(response: httpx.Response) -> AsyncIterator[dict]:
    async for line in response.aiter_lines():
        line = line.strip()
        if not line.startswith("data:"):
            continue
        data = line[5:].strip()
        if data == "[DONE]":
            return
        yield json.loads(data)


class Brain:
    def __init__(self, cfg: BrainConfig, tools: Toolbox, client: httpx.AsyncClient | None = None):
        self.cfg = cfg
        self.tools = tools
        self.client = client or httpx.AsyncClient(timeout=httpx.Timeout(60.0, connect=5.0))

    def _body(self, messages: list[dict]) -> dict:
        body = {
            "model": self.cfg.model,
            "messages": messages,
            "stream": True,
            "temperature": self.cfg.temperature,
            "max_tokens": self.cfg.max_tokens,
        }
        if self.tools.specs:
            body["tools"] = self.tools.specs
        if self.cfg.disable_thinking:
            body["chat_template_kwargs"] = {"enable_thinking": False}
        return body

    async def answer(
        self,
        history: list[dict],
        user_text: str,
        on_text: Callable[[str], Awaitable[None]],
        on_tool: Callable[[str], Awaitable[None]] | None = None,
    ) -> str:
        """Streams the answer to `user_text` through `on_text`, running tools between rounds; returns the whole text."""
        messages = [{"role": "system", "content": self.cfg.system_prompt}, *history, {"role": "user", "content": user_text}]
        spoken = ""
        for _ in range(self.cfg.max_tool_rounds + 1):
            r = await self._round(messages, on_text)
            spoken += r.content
            if r.finish != "tool_calls" and not r.calls:
                return spoken
            calls = [r.calls[i] for i in sorted(r.calls)]
            messages.append(
                {
                    "role": "assistant",
                    "content": r.content or None,
                    "tool_calls": [
                        {"id": c.id or f"call_{i}", "type": "function", "function": {"name": c.name, "arguments": c.arguments}}
                        for i, c in enumerate(calls)
                    ],
                }
            )
            for i, c in enumerate(calls):
                if on_tool:
                    await on_tool(c.name)
                log.info("tool %s %s", c.name, c.arguments)
                result = await self.tools.call(c.name, c.arguments)
                messages.append({"role": "tool", "tool_call_id": c.id or f"call_{i}", "content": result})
        log.warning("gave up after %d tool rounds", self.cfg.max_tool_rounds)
        return spoken

    async def _round(self, messages: list[dict], on_text: Callable[[str], Awaitable[None]]) -> _Round:
        r = _Round()
        async with self.client.stream("POST", self.cfg.url.rstrip("/") + "/chat/completions", json=self._body(messages)) as resp:
            if resp.status_code >= 400:
                await resp.aread()
                raise RuntimeError(f"brain answered {resp.status_code}: {resp.text[:300]}")
            async for chunk in _sse(resp):
                for choice in chunk.get("choices", []):
                    delta = choice.get("delta") or {}
                    text = delta.get("content")
                    if text:
                        r.content += text
                        await on_text(text)
                    for tc in delta.get("tool_calls") or []:
                        c = r.calls.setdefault(int(tc.get("index", 0)), _ToolCall())
                        c.id = tc.get("id") or c.id
                        fn = tc.get("function") or {}
                        c.name += fn.get("name") or ""
                        c.arguments += fn.get("arguments") or ""
                    if choice.get("finish_reason"):
                        r.finish = choice["finish_reason"]
        return r
