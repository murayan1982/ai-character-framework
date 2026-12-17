"""Request-local stream observations. No SDK objects or public result policy."""
from __future__ import annotations

from dataclasses import dataclass
from threading import RLock
from typing import Literal

from ._text_finish_reason import _FinishEvidence, _FinishReason, _scalar
from ._text_usage import _CHAT_FIELDS, _GEMINI_FIELDS, _TextUsage, _Usage, _normalize_usage
from .identity import GenerationId, SessionId, TurnId


_State = Literal["completed", "failed", "cancelled"]


@dataclass(frozen=True, slots=True, repr=False)
class _GenerationAttemptResult:
    session_id: SessionId
    turn_id: TurnId
    generation_id: GenerationId
    number: int
    provider: str | None
    model: str | None
    state: _State
    body: str
    finishes: tuple[str | int, ...]
    usages: tuple[_Usage, ...]
    provider_finish_reason: _FinishReason
    usage: _TextUsage | None = None

    @property
    def finish_reason(self) -> _FinishReason:
        if self.state == "failed":
            return "error"
        if self.state == "cancelled":
            return "unknown"
        return self.provider_finish_reason


def _read(obj, name):
    # Optional metadata must never turn a successful stream into a retry.
    try:
        return getattr(obj, name, None)
    except Exception:
        return None


def _hook(engine, name):
    # An old subclass overriding ask_stream must not inherit a bypass.
    if "ask_stream" in getattr(engine, "__dict__", {}):
        return None
    for cls in type(engine).__mro__:
        if name in vars(cls):
            return getattr(engine, name)
        if "ask_stream" in vars(cls):
            break
    return None


class _GenerationAttempt:
    def __init__(self, request, number, provider, model):
        self.request = request
        self.number = number
        self.provider = provider
        self.model = model
        self._parts = []
        self._finishes = []
        self._usages = []
        self._evidence = _FinishEvidence()

    def body_part(self, text):
        with self.request._lock:
            if self.request.active is self and type(text) is str and text:
                self._parts.append(text)

    def _observe(self, candidate, usage, fields, *, gemini=False, refused=False,
                 tool=False, block=None):
        index = _read(candidate, "index")
        if candidate is not None and index is None:
            index = 0  # Unindexed first choice in legacy streams.
        reason = _scalar(_read(candidate, "finish_reason"))
        values = []
        if usage is not None:
            for key in fields:
                value = _read(usage, key)
                kind = type(value)
                scalar = kind is int or kind is float or kind is bool or kind is str
                values.append((key, value if scalar else None))
        with self.request._lock:
            if self.request.active is not self:
                return
            finish = self._evidence.observe(
                index, reason, gemini=gemini, refused=refused, tool=tool, block=block,
            )
            if type(finish) in (str, int):
                self._finishes.append(finish)
            if usage is not None:
                self._usages.append(tuple(values))

    def chat_delta(self, chunk, choice):
        # Preserve the original getter exception while retaining choice metadata.
        delta = None
        try:
            delta = choice.delta
            return delta
        finally:
            self.chat_chunk(chunk, choice, delta)

    def chat_chunk(self, chunk, choice, delta):
        refusal = _read(delta, "refusal")
        self._observe(choice, _read(chunk, "usage"), _CHAT_FIELDS,
                      refused=type(refusal) is str and bool(refusal),
                      tool=(_read(delta, "tool_calls") is not None or
                            _read(delta, "function_call") is not None))

    def gemini_chunk(self, chunk, text=None):
        candidates = _read(chunk, "candidates")
        first = candidates[0] if type(candidates) in (list, tuple) and candidates else None
        parts = _read(_read(first, "content"), "parts")
        tool = type(parts) in (list, tuple) and any(
            _read(part, "function_call") is not None for part in parts
        )
        self._observe(first, _read(chunk, "usage_metadata"), _GEMINI_FIELDS,
                      gemini=True, tool=tool,
                      block=_scalar(_read(_read(chunk, "prompt_feedback"), "block_reason")))
        if text is not None:
            self.body_part(text)

    def finish(self, state: _State):
        request = self.request
        with request._lock:
            if request.active is not self:
                return
            request.active = None
            usages = tuple(self._usages)
            request.result = _GenerationAttemptResult(
                request.session_id, request.turn_id, request.generation_id,
                self.number, self.provider, self.model, state,
                "".join(self._parts), tuple(self._finishes), usages,
                self._evidence.resolve(), usage=_normalize_usage(self.provider, usages),
            )
            self._parts.clear()
            self._finishes.clear()
            self._usages.clear()


def _direct_stream(source):
    # The legacy facade consumed the iterator without delegating close.
    for item in source:
        yield item


class _GenerationRequestContext:
    """A turn owns one live attempt or its final snapshot, never a prior result."""

    def __init__(self, turn):
        self.session_id = turn.session_id
        self.turn_id = turn.turn_id
        self.generation_id = turn.generation_id
        self._lock = RLock()
        self._released = False
        self._count = 0
        self.active: _GenerationAttempt | None = None
        self.result: _GenerationAttemptResult | None = None

    def release(self):
        with self._lock:
            self._released = True
            if self.active is not None:
                self.active.finish("cancelled")

    def stream(self, engine, text):
        route = _hook(engine, "_stream_request")
        if route is not None:
            yield from route(text, self)
        else:
            yield from self.run(engine, text)

    def run(self, engine, text, *, legacy_stream=_direct_stream):
        provider = _read(engine, "provider_name")
        model = _read(engine, "model_name")
        with self._lock:
            if self._released:
                attempt = None
            else:
                self._count += 1
                self.result = None
                self.active = attempt = _GenerationAttempt(
                    self, self._count, provider if type(provider) is str else None,
                    model if type(model) is str else None,
                )
        # An invalidated character stream may continue, but cannot collect data.
        if attempt is None:
            yield from legacy_stream(engine.ask_stream(text))
            return
        state = "cancelled"
        try:
            observed = _hook(engine, "_stream_observed")
            if observed is None:
                yield from legacy_stream(engine.ask_stream(text))
            else:
                yield from observed(text, attempt)
            state = "completed"
        except Exception:
            state = "failed"
            raise
        finally:
            attempt.finish(state)
