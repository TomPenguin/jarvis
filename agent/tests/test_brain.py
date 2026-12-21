import json

import httpx
import pytest

from jarvis_agent.brain import Brain
from jarvis_agent.config import BrainConfig, WebSearchConfig
from jarvis_agent.tools import Toolbox, build_toolbox, make_web_search, WEB_SEARCH_SPEC


def sse(*chunks):
    body = "".join(f"data: {json.dumps(c, ensure_ascii=False)}\n\n" for c in chunks) + "data: [DONE]\n\n"
    return body.encode()


def text_chunk(t, finish=None):
    return {"choices": [{"index": 0, "delta": {"content": t}, "finish_reason": finish}]}


def tool_chunks(name, args, call_id="c1"):
    return [
        {"choices": [{"index": 0, "delta": {"tool_calls": [{"index": 0, "id": call_id, "type": "function", "function": {"name": name, "arguments": ""}}]}}]},
        {"choices": [{"index": 0, "delta": {"tool_calls": [{"index": 0, "function": {"arguments": args[:5]}}]}}]},
        {"choices": [{"index": 0, "delta": {"tool_calls": [{"index": 0, "function": {"arguments": args[5:]}}]}}]},
        {"choices": [{"index": 0, "delta": {}, "finish_reason": "tool_calls"}]},
    ]


class Fake:
    def __init__(self, *responses):
        self.responses = list(responses)
        self.requests = []

    def __call__(self, request: httpx.Request):
        self.requests.append(json.loads(request.content))
        return httpx.Response(200, content=self.responses.pop(0), headers={"content-type": "text/event-stream"})


def brain(fake, box=None, **cfg):
    client = httpx.AsyncClient(transport=httpx.MockTransport(fake))
    return Brain(BrainConfig(url="http://brain/v1", **cfg), box or Toolbox(), client)


async def test_streams_text_without_tools():
    fake = Fake(sse(text_chunk("はい、"), text_chunk("マスター。", "stop")))
    got = []

    async def on_text(t):
        got.append(t)

    out = await brain(fake).answer([{"role": "user", "content": "前"}], "こんにちは", on_text)
    assert out == "はい、マスター。" and got == ["はい、", "マスター。"]
    req = fake.requests[0]
    assert "tools" not in req
    assert req["chat_template_kwargs"] == {"enable_thinking": False}
    assert [m["role"] for m in req["messages"]] == ["system", "user", "user"]


async def test_tool_loop_runs_tool_and_feeds_result_back():
    calls = []

    async def fake_tool(args):
        calls.append(args)
        return json.dumps({"results": [{"title": "晴れ"}]}, ensure_ascii=False)

    box = Toolbox()
    box.add(WEB_SEARCH_SPEC, fake_tool)
    fake = Fake(sse(*tool_chunks("web_search", '{"query": "東京 天気"}')), sse(text_chunk("晴れです。", "stop")))
    tools_seen, texts = [], []

    async def on_text(t):
        texts.append(t)

    async def on_tool(name):
        tools_seen.append(name)

    out = await brain(fake, box).answer([], "天気は？", on_text, on_tool)
    assert out == "晴れです。"
    assert calls == [{"query": "東京 天気"}] and tools_seen == ["web_search"]
    second = fake.requests[1]["messages"]
    assert second[-2]["tool_calls"][0]["function"] == {"name": "web_search", "arguments": '{"query": "東京 天気"}'}
    assert second[-1] == {"role": "tool", "tool_call_id": "c1", "content": '{"results": [{"title": "晴れ"}]}'}
    assert fake.requests[0]["tools"][0]["function"]["name"] == "web_search"


async def test_tool_rounds_are_bounded():
    box = Toolbox()

    async def t(args):
        return "{}"

    box.add(WEB_SEARCH_SPEC, t)
    fake = Fake(*[sse(*tool_chunks("web_search", '{"query": "x"}')) for _ in range(3)])

    async def on_text(_):
        pass

    await brain(fake, box, max_tool_rounds=2).answer([], "q", on_text)
    assert len(fake.requests) == 3


async def test_unknown_tool_and_bad_arguments_become_results():
    box = Toolbox()
    assert "ありません" in await box.call("nope", "{}")
    box.add(WEB_SEARCH_SPEC, make_web_search(WebSearchConfig(enabled=True), search=lambda q: []))
    assert "JSON" in await box.call("web_search", "{oops")


def test_web_search_can_be_turned_off():
    assert len(build_toolbox(WebSearchConfig()).specs) == 1
    assert build_toolbox(WebSearchConfig(enabled=False)).specs == []


async def test_web_search_sends_only_the_query_and_trims_results():
    seen = []

    def search(q):
        seen.append(q)
        return [{"title": f"t{i}", "body": f"b{i}", "href": f"https://e/{i}"} for i in range(10)]

    tool = make_web_search(WebSearchConfig(enabled=True, max_results=2), search=search)
    out = json.loads(await tool({"query": " 東京 天気 "}))
    assert seen == ["東京 天気"]
    assert out["results"] == [{"title": "t0", "snippet": "b0", "url": "https://e/0"}, {"title": "t1", "snippet": "b1", "url": "https://e/1"}]


async def test_web_search_failure_is_reported_not_raised():
    def search(q):
        raise OSError("offline")

    out = json.loads(await make_web_search(WebSearchConfig(enabled=True), search=search)({"query": "x"}))
    assert "offline" in out["error"]


async def test_http_error_raises():
    client = httpx.AsyncClient(transport=httpx.MockTransport(lambda r: httpx.Response(500, text="no model")))
    b = Brain(BrainConfig(url="http://brain/v1"), Toolbox(), client)

    async def on_text(_):
        pass

    with pytest.raises(RuntimeError, match="500"):
        await b.answer([], "q", on_text)
