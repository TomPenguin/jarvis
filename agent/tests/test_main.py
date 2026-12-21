"""main.run against a fake speech server and a fake brain, with the audio devices replaced."""

import asyncio
import json

import httpx
import websockets

from jarvis_agent import main as agent_main


class FakeMic:
    def __init__(self, loop, device=""):
        self.queue = asyncio.Queue()
        self.queue.put_nowait(b"\x00\x00" * 1600)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        pass


class FakePlayer:
    played = []

    def __init__(self, device=""):
        pass

    def play(self, pcm):
        FakePlayer.played.append(pcm)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        pass


async def test_transcript_becomes_say_on_the_dialogue(tmp_path, monkeypatch):
    got = {"dialogue": [], "realtime": [], "audio": 0}
    said = asyncio.Event()

    async def handler(ws):
        path = ws.request.path
        if path == "/v1/dialogue":
            async for m in ws:
                if isinstance(m, bytes):
                    got["audio"] += 1
                    continue
                msg = json.loads(m)
                got["dialogue"].append(msg)
                if msg["type"] == "start":
                    await ws.send('{"type":"started","sample_rate":24000,"frame_samples":3200}')
                    await ws.send(b"\x01\x00" * 3200)
                if msg["type"] == "say":
                    await ws.send(json.dumps({"type": "text", "text": msg["text"], "forced": True}))
                    said.set()
        else:
            async for m in ws:
                msg = json.loads(m)
                got["realtime"].append(msg["type"])
                if msg["type"] == "session.update":
                    await ws.send(json.dumps({"type": "conversation.item.input_audio_transcription.completed", "transcript": "今何時？"}))

    def brain_reply(request):
        body = json.loads(request.content)
        assert body["messages"][-1] == {"role": "user", "content": "今何時？"}
        chunk = {"choices": [{"index": 0, "delta": {"content": "午後三時です。"}, "finish_reason": "stop"}]}
        return httpx.Response(200, content=f"data: {json.dumps(chunk, ensure_ascii=False)}\n\ndata: [DONE]\n\n".encode())

    real_client = httpx.AsyncClient
    monkeypatch.setattr(agent_main, "Microphone", FakeMic)
    monkeypatch.setattr(agent_main, "Player", FakePlayer)
    monkeypatch.setattr("jarvis_agent.brain.httpx.AsyncClient", lambda **kw: real_client(transport=httpx.MockTransport(brain_reply)))

    async with websockets.serve(handler, "127.0.0.1", 0) as server:
        port = server.sockets[0].getsockname()[1]
        card = tmp_path / "card.json"
        card.write_text(json.dumps({"language": "ja", "name": "ジャービス", "persona": ["a", "b"]}, ensure_ascii=False), encoding="utf-8")
        cfg = tmp_path / "config.toml"
        cfg.write_text(f'[speech]\nurl = "ws://127.0.0.1:{port}"\ncard = "{card.as_posix()}"\n[brain]\nurl = "http://brain/v1"\n', encoding="utf-8")
        task = asyncio.create_task(agent_main.run(cfg))
        await asyncio.wait_for(said.wait(), 5)
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)

    start = got["dialogue"][0]
    assert start["type"] == "start" and start["voice"] == "jarvis" and start["persona"] == "ab" and start["max_seconds"] == 600
    assert {"type": "say", "text": "午後三時です。", "mode": "replace"} in got["dialogue"]
    assert got["realtime"][0] == "session.update" and "input_audio_buffer.append" in got["realtime"]
    assert got["audio"] >= 1 and FakePlayer.played
