"""The brain's tools. web_search sends only the query to DuckDuckGo, and only when [web_search] enabled is true."""

from __future__ import annotations

import asyncio
import json
from typing import Any, Awaitable, Callable

from .config import WebSearchConfig

ToolFn = Callable[[dict], Awaitable[str]]

WEB_SEARCH_SPEC = {
    "type": "function",
    "function": {
        "name": "web_search",
        "description": "インターネットを検索して、最新の情報（ニュース、天気、営業時間、出来事など）の上位の結果を返す。",
        "parameters": {
            "type": "object",
            "properties": {"query": {"type": "string", "description": "検索語。短い日本語のキーワード。"}},
            "required": ["query"],
        },
    },
}


def ddgs_search(cfg: WebSearchConfig) -> Callable[[str], list[dict[str, Any]]]:
    def search(query: str) -> list[dict[str, Any]]:
        from ddgs import DDGS  # imported only when search is enabled and used

        return DDGS().text(query, region=cfg.region, max_results=cfg.max_results, backend=cfg.backend) or []

    return search


def make_web_search(cfg: WebSearchConfig, search: Callable[[str], list[dict[str, Any]]] | None = None) -> ToolFn:
    search = search or ddgs_search(cfg)

    async def web_search(args: dict) -> str:
        query = str(args.get("query", "")).strip()
        if not query:
            return json.dumps({"error": "query が空です"}, ensure_ascii=False)
        try:
            hits = await asyncio.to_thread(search, query)
        except Exception as e:  # network failures become a result the brain can speak about
            return json.dumps({"error": f"検索に失敗しました: {e}"}, ensure_ascii=False)
        results = [
            {"title": h.get("title", ""), "snippet": h.get("body", ""), "url": h.get("href", "")} for h in hits[: cfg.max_results]
        ]
        return json.dumps({"query": query, "results": results}, ensure_ascii=False)

    return web_search


class Toolbox:
    def __init__(self) -> None:
        self.specs: list[dict] = []
        self._fns: dict[str, ToolFn] = {}

    def add(self, spec: dict, fn: ToolFn) -> None:
        self.specs.append(spec)
        self._fns[spec["function"]["name"]] = fn

    async def call(self, name: str, arguments: str) -> str:
        fn = self._fns.get(name)
        if fn is None:
            return json.dumps({"error": f"{name} という道具はありません"}, ensure_ascii=False)
        try:
            args = json.loads(arguments) if arguments else {}
        except json.JSONDecodeError:
            return json.dumps({"error": "引数が JSON ではありません"}, ensure_ascii=False)
        return await fn(args if isinstance(args, dict) else {})


def build_toolbox(cfg: WebSearchConfig) -> Toolbox:
    box = Toolbox()
    if cfg.enabled:
        box.add(WEB_SEARCH_SPEC, make_web_search(cfg))
    return box
