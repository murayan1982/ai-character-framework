"""Request-local stream observations. No SDK objects or public result policy."""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from inspect import getattr_static
from numbers import Number
from threading import RLock
from typing import Literal

from ._text_finish_reason import _FinishEvidence, _FinishReason, _scalar
from ._text_usage import _CHAT_FIELDS, _GEMINI_FIELDS, _TextUsage, _Usage, _normalize_usage
from ._raw_text_buffer import _InvalidBody, _RawTextBuffer
from .public_safety import PublicErrorClassification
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


@dataclass(frozen=True, slots=True, repr=False)
class _RawCompletion:
    attempt: _GenerationAttemptResult | None
    body_received: bool
    incomplete: bool
    overflow: bool
    cancellation: str | None
    failure: PublicErrorClassification | None


def _field(obj, name, default=None):
    """Allow omitted optional fields, but never hide a failing property."""
    try:
        return getattr(obj, name)
    except AttributeError:
        if getattr_static(obj, name, _MISSING) is _MISSING:
            return default
        raise _InvalidBody from None
    except Exception:
        raise _InvalidBody from None


_MISSING = object()


def _require_record(value):
    # SDK records expose attributes. Scalars, mappings and sequences are not
    # empty provider records, even if all their optional fields appear absent.
    if issubclass(type(value), (Number, Mapping, Sequence, set, frozenset)):
        raise _InvalidBody
    if not any("__dict__" in vars(cls) or "__slots__" in vars(cls)
               for cls in type(value).__mro__):
        raise _InvalidBody


class _ChunkMetadata:
    """Delay malformed metadata failure only until independent evidence is read."""

    def __init__(self):
        self.invalid = False

    def get(self, obj, name):
        try:
            return _field(obj, name)
        except _InvalidBody:
            self.invalid = True
            return None

    def record(self, obj):
        try:
            _require_record(obj)
        except _InvalidBody:
            self.invalid = True
            return False
        return True

    def check(self):
        if self.invalid:
            raise _InvalidBody


class _RawAttempt(_GenerationAttempt):
    def __init__(self, request, provider, model):
        super().__init__(request, 1, provider, model)
        self.buffer = _RawTextBuffer()
        self.selected = None
        self.candidate_inconsistent = False
        self.sealed = False

    def accepting(self):
        with self.request._lock:
            return self.request.active is self and not self.sealed

    def body_part(self, text):
        with self.request._lock:
            if self.accepting():
                self.buffer.append(text)

    def _observe(self, *args, **kwargs):
        # The inherited character callbacks must not reopen a sealed raw trial.
        return

    def _record(self, index, reason=None, *, refused=False, tool=False, block=None):
        with self.request._lock:
            if not self.accepting():
                return False
            value = self._evidence.observe(
                index, reason, gemini=self.provider == "google",
                refused=refused, tool=tool, block=block,
            )
            if type(value) in (int, str):
                self._finishes.append(value)
            if index is None:  # Request-level prompt feedback, not a candidate.
                return False
            if type(index) is not int or index < 0 or (
                self.selected is not None and index != self.selected
            ):
                self.candidate_inconsistent = True
                return False
            self.selected = index
            return True

    def consume(self, chunk):
        if not self.accepting():
            return
        _require_record(chunk)
        google = self.provider == "google"
        # Usage is independent of candidate structure. Read each SDK field once.
        usage = _read(chunk, "usage_metadata" if google else "usage")
        if usage is not None:
            fields = _GEMINI_FIELDS if google else _CHAT_FIELDS
            values = tuple((key, _read(usage, key)) for key in fields)
            with self.request._lock:
                if self.accepting():
                    self._usages.append(tuple(
                        (key, value if type(value) is int else None) for key, value in values
                    ))
        metadata = _ChunkMetadata()
        if google:
            feedback = metadata.get(chunk, "prompt_feedback")
            if feedback is not None and metadata.record(feedback):
                self._record(None, block=_scalar(metadata.get(feedback, "block_reason")))
            choices = _field(chunk, "candidates")
            if choices is None:
                metadata.check()
                return
        else:
            choices = _field(chunk, "choices")
        if type(choices) not in (list, tuple):
            raise _InvalidBody
        if not choices:
            metadata.check()
            return
        choice = choices[0]
        _require_record(choice)
        reason = _scalar(metadata.get(choice, "finish_reason"))
        index = _field(choice, "index")
        if index is None:
            index = 0
        if not self._record(index, reason):
            metadata.check()
            return
        if google:
            self._consume_google(choice, index, metadata)
        else:
            self._consume_chat(choice, index, metadata)

    def _consume_google(self, choice, index, metadata):
        content = _field(choice, "content")
        parts = _field(content, "parts", _MISSING) if content is not None else None
        if parts is None:
            metadata.check()
            return
        if type(parts) not in (tuple, list):
            raise _InvalidBody

        # Inspect the whole selected candidate before a bad text or overflow
        # can end this attempt. Keep only positions, never a second body.
        positions = []
        for pos, part in enumerate(parts):
            if not self.accepting():
                return
            if not metadata.record(part):
                continue
            if metadata.get(part, "function_call") is not None:
                self._record(index, tool=True)
                continue
            thought = metadata.get(part, "thought")
            if thought is None or thought is False:
                positions.append(pos)
            elif thought is not True:
                metadata.invalid = True
        metadata.check()
        for pos in positions:
            if not self.accepting():
                return
            text = _field(parts[pos], "text")
            if text is not None:
                self.body_part(text)

    def _consume_chat(self, choice, index, metadata):
        delta = _field(choice, "delta", _MISSING)
        if delta is _MISSING:
            raise _InvalidBody
        if delta is None:
            metadata.check()
            return
        _require_record(delta)
        refusal = metadata.get(delta, "refusal")
        tool = (metadata.get(delta, "tool_calls") is not None or
                metadata.get(delta, "function_call") is not None)
        self._record(index, refused=type(refusal) is str and bool(refusal), tool=tool)
        metadata.check()
        text = _field(delta, "content")
        if text is not None:
            self.body_part(text)

    def finish(self, state):
        with self.request._lock:
            if self.request.active is not self:
                return
            self.sealed = True
            try:
                super().finish(state)
                snapshot = self.request.result
                if snapshot.finish_reason == "stop":
                    body = self.buffer.take()
                    if body and not body.isspace():
                        self.request.result = replace(snapshot, body=body)
            finally:
                self.buffer.discard()


class _RawRequest(_GenerationRequestContext):
    """A direct, single-use request. No legacy stream or route fallback."""

    def __init__(self, turn):
        super().__init__(turn)
        self.cancellation = None

    def cancel(self, reason):
        with self._lock:
            if not self.cancellation or reason == "close":
                self.cancellation = reason
            self.release()

    def execute(self, engine, hook, text, classify, snapshot):
        with self._lock:
            if self._released or self._count:
                return _RawCompletion(None, False, True, False, self.cancellation, None)
            self._count = 1
            attempt = _RawAttempt(self, engine.provider_name, engine.model_name)
            self.active = attempt

        source = iterator = failure = None
        incomplete = True
        try:
            if attempt.accepting():
                source = hook(engine, text, attempt.accepting, snapshot)
                iterator = iter(source)
                while attempt.accepting():
                    try:
                        chunk = next(iterator)
                    except StopIteration:
                        incomplete = False
                        break
                    attempt.consume(chunk)
                    del chunk
        except _InvalidBody:
            pass  # Incomplete input uses the policy's non-retryable error.
        except Exception as exc:
            failure = classify(exc)
            incomplete = False
        finally:
            # Seal before invoking provider cleanup, without holding our lock.
            with self._lock:
                attempt.sealed = True
                if failure or incomplete:
                    attempt.buffer.discard()
            try:
                close = getattr(source, "close", None)
                if close is None and iterator is not source:
                    close = getattr(iterator, "close", None)
                if close is not None:
                    close()
            except Exception as exc:
                if not failure and not incomplete and not self.cancellation:
                    failure = classify(exc)
            finally:
                with self._lock:
                    attempt.finish("failed" if failure or incomplete else "completed")
                    self.release()
        if failure is not None and attempt.candidate_inconsistent:
            failure = replace(failure, retryable=False)
        return _RawCompletion(
            self.result, attempt.buffer.body_received, incomplete,
            attempt.buffer.overflow, self.cancellation, failure,
        )
