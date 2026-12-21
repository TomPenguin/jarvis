"""Microphone in and Haru's voice out, 16-bit mono at 24 kHz, through sounddevice (PortAudio)."""

from __future__ import annotations

import asyncio
import threading

from .protocol import SAMPLE_RATE

BLOCK = 1600  # 67 ms


def _device(name: str):
    if not name:
        return None
    return int(name) if name.isdigit() else name


class Player:
    """A jitter buffer the output callback drains; silence when it runs dry."""

    def __init__(self, device: str = ""):
        import sounddevice as sd

        self._buf = bytearray()
        self._lock = threading.Lock()
        self._stream = sd.RawOutputStream(
            samplerate=SAMPLE_RATE, channels=1, dtype="int16", blocksize=BLOCK, device=_device(device), callback=self._callback
        )

    def _callback(self, out, frames, time, status):  # noqa: ARG002
        n = len(out)
        with self._lock:
            chunk = bytes(self._buf[:n])
            del self._buf[:n]
        out[: len(chunk)] = chunk
        if len(chunk) < n:
            out[len(chunk) :] = b"\x00" * (n - len(chunk))

    def play(self, pcm16: bytes) -> None:
        with self._lock:
            self._buf += pcm16
            # Never fall more than two seconds behind: drop the oldest audio.
            excess = len(self._buf) - SAMPLE_RATE * 2
            if excess > 0:
                del self._buf[:excess]

    def __enter__(self):
        self._stream.start()
        return self

    def __exit__(self, *exc):
        self._stream.stop()
        self._stream.close()


class Microphone:
    """Pushes each block of the microphone into an asyncio queue."""

    def __init__(self, loop: asyncio.AbstractEventLoop, device: str = ""):
        import sounddevice as sd

        self.queue: asyncio.Queue[bytes] = asyncio.Queue(maxsize=200)
        self._loop = loop
        self._stream = sd.RawInputStream(
            samplerate=SAMPLE_RATE, channels=1, dtype="int16", blocksize=BLOCK, device=_device(device), callback=self._callback
        )

    def _callback(self, data, frames, time, status):  # noqa: ARG002
        block = bytes(data)
        self._loop.call_soon_threadsafe(self._put, block)

    def _put(self, block: bytes) -> None:
        if self.queue.full():
            self.queue.get_nowait()
        self.queue.put_nowait(block)

    def __enter__(self):
        self._stream.start()
        return self

    def __exit__(self, *exc):
        self._stream.stop()
        self._stream.close()

