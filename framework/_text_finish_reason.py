"""Attempt-local finish evidence. Never retain SDK objects or refusal text."""
from __future__ import annotations

from enum import Enum
from typing import Literal


_FinishReason = Literal[
    "stop", "length", "refused", "content_filter", "interrupted", "error", "unknown"
]
_FILTERS = frozenset({
    "SAFETY", "BLOCKLIST", "PROHIBITED_CONTENT", "SPII", "RECITATION",
    "IMAGE_SAFETY", "IMAGE_PROHIBITED_CONTENT", "IMAGE_RECITATION",
})
_BLOCKS = frozenset({
    "SAFETY", "BLOCKLIST", "PROHIBITED_CONTENT", "IMAGE_SAFETY", "MODEL_ARMOR", "JAILBREAK",
})


def _scalar(value):
    if issubclass(type(value), Enum):
        try:
            return value.value
        except Exception:
            return None
    return value


class _FinishEvidence:
    def __init__(self):
        self._index: int | None = None
        self._seen: set[_FinishReason] = set()

    def observe(self, index, reason, *, gemini, refused, tool, block) -> str | int | None:
        """Return only the selected candidate's scalar for the raw snapshot."""
        # Prompt feedback belongs to the whole request, even without candidates.
        if block is not None:
            self._seen.add("content_filter" if type(block) is str and block in _BLOCKS
                           else "unknown")
        if index is None:
            return
        if type(index) is not int or index < 0:
            self._seen.add("unknown")
            return
        if self._index is None:
            self._index = index
        if index != self._index:
            # Character still consumes the leading candidate's text. A switch
            # permanently invalidates stop/length, even if the index returns.
            self._seen.add("unknown")
            return
        if refused:
            self._seen.add("refused")
        if tool:
            self._seen.add("unknown")
        if reason is None:
            return
        if type(reason) is not str:
            self._seen.add("unknown")
        elif gemini:
            if reason in _FILTERS:
                self._seen.add("content_filter")
            elif reason == "STOP":
                self._seen.add("stop")
            elif reason == "MAX_TOKENS":
                self._seen.add("length")
            elif reason != "FINISH_REASON_UNSPECIFIED":
                self._seen.add("unknown")
        elif reason in ("stop", "length", "content_filter"):
            self._seen.add(reason)
        else:
            self._seen.add("unknown")
        return reason if type(reason) in (str, int) else None

    def resolve(self) -> _FinishReason:
        if "content_filter" in self._seen:
            return "content_filter"
        if "refused" in self._seen:
            return "refused"
        if self._seen == {"stop"}:
            return "stop"
        if self._seen == {"length"}:
            return "length"
        return "unknown"
