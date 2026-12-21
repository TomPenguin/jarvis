import base64
import json

from jarvis_agent import protocol


def test_say_messages():
    assert json.loads(protocol.say("こんにちは。")) == {"type": "say", "text": "こんにちは。", "mode": "append"}
    assert json.loads(protocol.say("x", "replace"))["mode"] == "replace"
    assert json.loads(protocol.say_cancel()) == {"type": "say_cancel"}
    try:
        protocol.say("x", "insert")
    except ValueError:
        pass
    else:
        raise AssertionError("bad mode accepted")


def test_start_carries_card_voice_and_length():
    m = json.loads(protocol.dialogue_start({"name": "ジャービス", "language": "ja"}, "jarvis", 600))
    assert m == {"type": "start", "sample_rate": 24000, "max_seconds": 600, "name": "ジャービス", "language": "ja", "voice": "jarvis"}
    assert "voice" not in json.loads(protocol.dialogue_start({}, None, 60))


def test_parse_dialogue_events():
    ev = protocol.parse_dialogue('{"type":"text","text":"お","forced":true}')
    assert (ev.type, ev.text, ev.forced) == ("text", "お", True)
    assert protocol.parse_dialogue('{"type":"text","text":"a"}').forced is False
    assert protocol.parse_dialogue('{"type":"said"}').type == "said"
    ev = protocol.parse_dialogue('{"type":"started","sample_rate":24000,"frame_samples":3200}')
    assert (ev.sample_rate, ev.frame_samples) == (24000, 3200)
    assert protocol.parse_dialogue('{"type":"error","error":{"message":"boom"}}').error == "boom"


def test_realtime_messages():
    s = json.loads(protocol.session_update("haas-ja-v1.5", "ja", 400))
    inp = s["session"]["audio"]["input"]
    assert s["session"]["type"] == "transcription"
    assert inp["transcription"] == {"model": "haas-ja-v1.5", "language": "ja"}
    assert inp["turn_detection"] == {"type": "server_vad", "silence_duration_ms": 400}
    a = json.loads(protocol.audio_append(b"\x01\x02"))
    assert base64.b64decode(a["audio"]) == b"\x01\x02"
    ev = protocol.parse_realtime('{"type":"conversation.item.input_audio_transcription.completed","transcript":"明日の天気は？"}')
    assert ev.transcript == "明日の天気は？"
