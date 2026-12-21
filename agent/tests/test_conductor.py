import asyncio
import json

from jarvis_agent.conductor import Conductor
from jarvis_agent.config import AsrConfig, BrainConfig, load, load_card


class FakeBrain:
    def __init__(self, parts, tool=False, delay=0.0):
        self.parts, self.tool, self.delay = parts, tool, delay
        self.calls = []

    async def answer(self, history, user_text, on_text, on_tool=None):
        self.calls.append((list(history), user_text))
        if self.tool and on_tool:
            await on_tool("web_search")
        for p in self.parts:
            await asyncio.sleep(self.delay)
            await on_text(p)
        return "".join(self.parts)


def make(brain, **brain_cfg):
    sent = []

    async def send(m):
        sent.append(json.loads(m))

    c = Conductor(brain, send, AsrConfig(min_chars=2, ignore=["うん", "はい"]), BrainConfig(**brain_cfg))
    return c, sent


async def test_answer_goes_to_haru_sentence_by_sentence():
    c, sent = make(FakeBrain(["明日は", "晴れです。傘は", "要りません。"]))
    await c.on_transcript("明日の天気は？")
    await c.wait()
    says = [m for m in sent if m["type"] == "say"]
    assert [(m["text"], m["mode"]) for m in says] == [("明日は晴れです。", "replace"), ("傘は要りません。", "append")]
    assert sent[0] == {"type": "say_cancel"}


async def test_backchannels_do_not_reach_the_brain():
    b = FakeBrain(["x。"])
    c, sent = make(b)
    for t in ["うん。", "はい", "あ", "  "]:
        await c.on_transcript(t)
    await c.wait()
    assert b.calls == [] and sent == []


async def test_tool_filler_is_said_first():
    c, sent = make(FakeBrain(["晴れです。"], tool=True), tool_filler="お調べします。")
    await c.on_transcript("天気を調べて")
    await c.wait()
    assert [m["text"] for m in sent if m["type"] == "say"] == ["お調べします。", "晴れです。"]


async def test_new_turn_cancels_the_old_answer_and_keeps_history():
    slow = FakeBrain(["一。", "二。", "三。"], delay=0.05)
    c, sent = make(slow)
    await c.on_transcript("長い話をして")
    await asyncio.sleep(0.07)
    c.on_haru_text("一。", True)
    await c.on_transcript("やっぱりいい")
    await c.wait()
    history, text = slow.calls[1]
    assert text == "やっぱりいい"
    assert history == [{"role": "user", "content": "長い話をして"}, {"role": "assistant", "content": "一。"}]
    assert {"type": "say_cancel"} in sent[1:]


async def test_haru_s_own_words_are_not_remembered():
    b = FakeBrain(["はい。"])
    c, _ = make(b)
    await c.on_transcript("ただいま")
    await c.wait()
    c.on_haru_text("ご主人様にお電話いたします。", False)
    c.on_haru_text("おかえりなさいませ。", True)
    await c.on_transcript("今日は寒いね")
    await c.wait()
    history, _ = b.calls[1]
    assert history == [{"role": "user", "content": "ただいま"}, {"role": "assistant", "content": "おかえりなさいませ。"}]


async def test_history_is_bounded_and_starts_with_user():
    c, _ = make(FakeBrain([]), history_messages=3)
    for i in range(4):
        await c.on_transcript(f"質問{i}")
        await c.wait()
        c.on_haru_text(f"答え{i}", True)
    assert len(c.history) <= 3 and c.history[0]["role"] == "user"


def test_repo_config_and_card_load():
    from pathlib import Path

    root = Path(__file__).resolve().parents[2]
    cfg = load(root / "agent" / "config.toml")
    assert cfg.web_search.enabled is True
    card = load_card(cfg)
    assert card["name"] == "ジャービス" and isinstance(card["persona"], str) and card["language"] == "ja"
