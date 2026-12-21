"""Cuts the brain's streamed answer into sentences Haru can say one at a time, and cleans what is not for speaking."""

from __future__ import annotations

import re

_ENDS = "。！？!?\n"
_LINK = re.compile(r"\[([^\]]*)\]\([^)]*\)")
_URL = re.compile(r"https?://[!-~]+")
_MARKUP = re.compile(r"[*_#`>|~]+|^\s*[-・●]\s*", re.MULTILINE)


def clean(text: str) -> str:
    """Drops URLs and Markdown marks, and squeezes white space."""
    text = _LINK.sub(r"\1", text)
    text = _URL.sub("", text)
    text = _MARKUP.sub("", text)
    return re.sub(r"\s+", " ", text).strip()


class SentenceSplitter:
    """Feed text as it streams; get back each sentence once it ends. Past `max_chars`, a comma ends a piece too."""

    def __init__(self, max_chars: int = 60):
        self.max_chars = max_chars
        self._buf = ""

    def feed(self, text: str) -> list[str]:
        self._buf += text
        out: list[str] = []
        while True:
            cut = self._find_cut()
            if cut < 0:
                break
            piece, self._buf = self._buf[: cut + 1], self._buf[cut + 1 :]
            piece = clean(piece)
            if piece:
                out.append(piece)
        return out

    def flush(self) -> list[str]:
        piece, self._buf = clean(self._buf), ""
        return [piece] if piece else []

    def _find_cut(self) -> int:
        for i, ch in enumerate(self._buf):
            if ch in _ENDS:
                # Keep closing quotes and brackets with the sentence they end.
                j = i
                while j + 1 < len(self._buf) and self._buf[j + 1] in "」』）)" + _ENDS:
                    j += 1
                if j + 1 == len(self._buf) and self._buf[j] in "!?！？":
                    return -1  # "?!" may follow
                return j
        if len(self._buf) > self.max_chars:
            comma = max(self._buf.rfind("、"), self._buf.rfind(","))
            if comma > 0:
                return comma
        return -1
