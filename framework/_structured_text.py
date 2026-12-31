"""Collect structured text without character-mode processing or partial delivery."""
from dataclasses import dataclass, field
import json
from threading import Event

from ._structured_schema import DataLimit, validate_instance
from ._text_usage import _CHAT_FIELDS, _normalize_usage
from .text_chat_result import TextChatResult, TextChatUsage


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError
        result[key] = value
    return result


def _invalid_number(value):
    raise ValueError


def _integer(token):
    if len(token) > 17:
        raise ValueError
    return int(token)


def _parse(text):
    depth = 0
    quoted = escaped = False
    for ch in text:
        if escaped:
            escaped = False
        elif quoted:
            if ch == "\\":
                escaped = True
            elif ch == '"':
                quoted = False
        elif ch == '"':
            quoted = True
        elif ch in "[{":
            depth += 1
            if depth > 16:
                raise DataLimit
        elif ch in "]}":
            depth -= 1
    root = json.loads(text, object_pairs_hook=_unique, parse_int=_integer,
                      parse_float=_invalid_number, parse_constant=_invalid_number)
    pending = [(root, 1)]
    count = 0
    while pending:
        node, level = pending.pop()
        count += 1
        if count > 8192 or level > 16:
            raise DataLimit
        if type(node) is dict:
            for key, value in node.items():
                key.encode("utf8")
                pending.append((value, level + 1))
        elif type(node) is list:
            pending.extend((value, level + 1) for value in node)
        elif type(node) is str:
            node.encode("utf8")
    return root


def _failure(reason="unknown", code="provider_request_failed"):
    return TextChatResult.failed(finish_reason=reason, public_error_code=code)


def _exception_result(error):
    from openai import APITimeoutError, AuthenticationError, RateLimitError

    if isinstance(error, (APITimeoutError, TimeoutError)):
        return _failure("error", "timeout")
    if isinstance(error, AuthenticationError):
        return _failure("error", "authentication_required")
    if isinstance(error, RateLimitError):
        return _failure("error", "rate_limited")
    return _failure("error")


@dataclass(repr=False)
class StructuredTurn:
    context: object
    epoch: int
    sent: bool = False
    result: TextChatResult | None = None
    usage: TextChatUsage | None = None
    started: Event = field(default_factory=Event)


class _Collector:
    def __init__(self):
        self.parts = []
        self.size = 0
        self.finish = None
        self.refused = self.filtered = self.invalid = self.usage_only = False
        self.usage = {}

    def consume(self, chunk):
        usage = getattr(chunk, "usage", None)
        if usage is not None:
            for name in _CHAT_FIELDS:
                val = getattr(usage, name, None)
                if type(val) is int and val >= 0:
                    self.usage[name] = val
        choices = getattr(chunk, "choices", None)
        if type(choices) is not list:
            self.invalid = True
            return
        if self.usage_only:
            self.invalid = True
        if not choices:
            self.usage_only = True
            if usage is None:
                self.invalid = True
            return
        if len(choices) != 1 or self.finish is not None:
            self.invalid = True
        # A malformed sequence can still carry higher-priority refusal or filter evidence.
        for choice in choices:
            index = getattr(choice, "index", None)
            if type(index) is not int or index != 0:
                self.invalid = True
            reason = getattr(choice, "finish_reason", None)
            if reason is not None:
                if type(reason) is not str or reason not in ("stop", "length", "content_filter"):
                    self.invalid = True
                elif reason == "content_filter":
                    self.filtered = True
                if self.finish is None:
                    self.finish = reason
            self._delta(getattr(choice, "delta", None))

    def _delta(self, delta):
        from openai.types.chat.chat_completion_chunk import (
            ChoiceDelta, ChoiceDeltaFunctionCall, ChoiceDeltaToolCall,
        )
        if not isinstance(delta, ChoiceDelta):
            self.invalid = True
            return
        role = getattr(delta, "role", None)
        if role is not None and (type(role) is not str or role != "assistant"):
            self.invalid = True
        refusal = getattr(delta, "refusal", None)
        if refusal is not None:
            if type(refusal) is not str:
                self.invalid = True
            elif refusal:
                self.refused = True
        tools = getattr(delta, "tool_calls", None)
        function = getattr(delta, "function_call", None)
        if tools is not None and (type(tools) is not list or
                                  any(not isinstance(item, ChoiceDeltaToolCall) for item in tools)):
            self.invalid = True
        elif function is not None and not isinstance(function, ChoiceDeltaFunctionCall):
            self.invalid = True
        elif tools or function is not None:
            self.invalid = True
        content = getattr(delta, "content", None)
        if content is None or (type(content) is str and not content):
            return
        if type(content) is not str:
            self.invalid = True
            return
        if len(content) > 131072 - self.size:
            raise DataLimit
        try:
            self.size += len(content.encode("utf8"))
        except UnicodeError:
            self.invalid = True
            return
        if self.size > 131072:
            raise DataLimit
        self.parts.append(content)

    def result(self, schema):
        if self.refused:
            return TextChatResult("rejected", finish_reason="refused")
        if self.filtered:
            return TextChatResult("blocked", finish_reason="content_filter")
        if self.invalid or self.finish not in ("length", "stop"):
            return _failure()
        if self.finish == "length":
            return _failure("length")
        text = "".join(self.parts)
        if not text.strip():
            return _failure("stop", "empty_response")
        try:
            if validate_instance(schema, _parse(text)):
                return TextChatResult.completed(text, finish_reason="stop")
        except DataLimit:
            raise
        except ValueError:
            pass
        return _failure("stop")


def collect(engine, messages, authorize, observe):
    collector = _Collector()
    try:
        stream = engine._open_structured_stream(messages, authorize)
        if stream is None:
            return _failure("error")
        try:
            # A None observation checks ownership without replacing recorded usage.
            if not observe(None):
                return _failure("error")
            chunks = iter(stream)
            while True:
                if not observe(None):
                    return _failure("error")
                try:
                    chunk = next(chunks)
                except StopIteration:
                    break
                if not observe(None):
                    return _failure("error")
                try:
                    collector.consume(chunk)
                finally:
                    usage = _normalize_usage("openai", (tuple(collector.usage.items()),))
                    active = observe(usage)
                if not active:
                    return _failure("error")
        finally:
            stream.close()
        return collector.result(json.loads(engine._settings.structured_output)["schema"])
    except DataLimit:
        return _failure("error")
    except Exception as error:
        return _exception_result(error)
