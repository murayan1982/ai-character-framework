"""Offline FW-610-4d contracts. Method numbers correspond to 4D-01 through 48."""
import copy
import hashlib
import inspect
import subprocess
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from dataclasses import FrozenInstanceError, asdict, astuple, fields, replace
from threading import Barrier
from types import MethodType, SimpleNamespace as NS
from typing import get_args
from unittest.mock import Mock, patch

import framework
from framework import facade
from framework._text_generation_result import _GenerationAttemptResult, _GenerationRequestContext
from framework._text_result_policy import _public_observation, _raw_result
from framework._text_usage import _TextUsage
from framework.public_api import PUBLIC_API_NAMES
from framework.public_safety import PublicErrorClassification
from framework.text_chat_result import TextChatFinishReason, TextChatResult, TextChatUsage
from framework.version import FRAMEWORK_SOURCE_VERSION, TEXT_CHAT_API_VERSION
from tests import test_text_generation_attempts as fixtures
from tests.test_text_usage import chat, google


OLD = ("outcome", "text", "public_error_code", "safe_message", "retryable", "public_metadata")
ARGS = ("completed", "A", None, "safe", False, {"boundary": "text_chat"})
USAGE = TextChatUsage(0, 3, 9)


def snapshot(reason="stop", state="completed", body=""):
    return _GenerationAttemptResult(
        session_id=framework.SessionId.new(), turn_id=framework.TurnId.new(),
        generation_id=framework.GenerationId.new(), number=1, provider="openai", model="fake",
        state=state, body=body, finishes=(), usages=(), provider_finish_reason=reason,
        usage=_TextUsage(0, 3, 9),
    )


class ValueTests(unittest.TestCase):
    def test_r1_legacy_subclass_factories(self):
        calls = []

        class OldResult(TextChatResult):
            def __init__(self, outcome, text=None, public_error_code=None,
                         safe_message=None, retryable=False, public_metadata=None):
                calls.append(outcome)
                super().__init__(outcome, text, public_error_code, safe_message,
                                 retryable, public_metadata or {})

        metadata = {"boundary": "text_chat"}
        for name, args, options, code, retry in (
            ("completed", ("X",), {}, None, False),
            ("failed", (), {"public_error_code": "timeout", "retryable": True}, "timeout", True),
            ("interrupted", (), {}, "request_cancelled", True),
        ):
            with self.subTest(factory=name):
                calls.clear()
                factory = getattr(OldResult, name)
                plain = factory(*args)
                self.assertIs(type(plain), OldResult)
                self.assertEqual(calls, [name])
                self.assertEqual(astuple(plain), (
                    name, "X" if args else None, "unknown_error" if name == "failed" else code,
                    None, name == "interrupted", {}, "unknown", None))
                calls.clear()
                legacy = factory(*args, safe_message="safe", public_metadata=metadata, **options)
                self.assertEqual(calls, [name])
                self.assertIs(type(legacy), OldResult)
                self.assertEqual(astuple(legacy), (
                    name, "X" if args else None, code, "safe", retry, metadata, "unknown", None))

            build = getattr(TextChatResult, name)
            current = build(*args, finish_reason="length", usage=USAGE)
            self.assertEqual((current.finish_reason, current.usage), ("length", USAGE))
            self.assertEqual(current, build(*args))
            self.assertEqual(repr(current), repr(build(*args)))
            self.assertIsNone(build(*args, usage=TextChatUsage()).usage)
            with self.assertRaises(TypeError):
                build(*args, usage=object())

        class RaisingResult(TextChatResult):
            def __init__(self, **kwargs):
                calls.append(kwargs["outcome"])
                raise TypeError("constructor failure")

        calls.clear()
        with self.assertRaisesRegex(TypeError, "constructor failure"):
            RaisingResult.failed(usage=USAGE)
        self.assertEqual(calls, ["failed"])

    def test_01_positional(self):
        r = TextChatResult(*ARGS)
        self.assertEqual(astuple(r)[:6], ARGS)
        self.assertIs(r.public_metadata, ARGS[-1])
        self.assertTrue(r.is_completed and r.has_text)
        self.assertFalse(r.is_failed or r.is_interrupted)

    def test_02_keywords(self):
        self.assertEqual(TextChatResult(**dict(zip(OLD, ARGS))), TextChatResult(*ARGS))
        self.assertIsNot(TextChatResult("failed").public_metadata, TextChatResult("failed").public_metadata)

    def test_03_defaults(self):
        for r in (TextChatResult("completed"), TextChatResult.completed("A"),
                  TextChatResult.failed(), TextChatResult.interrupted()):
            self.assertEqual((r.finish_reason, r.usage), ("unknown", None))
        self.assertEqual(set(get_args(TextChatFinishReason)),
                         {"stop", "length", "refused", "content_filter", "interrupted", "error", "unknown"})

    def test_04_keyword_only(self):
        for extra in (("stop",), ("stop", USAGE)):
            with self.assertRaises(TypeError):
                TextChatResult(*ARGS, *extra)
        for fn in (TextChatResult, TextChatResult.completed, TextChatResult.failed, TextChatResult.interrupted):
            params = inspect.signature(fn).parameters
            for name, default in (("finish_reason", "unknown"), ("usage", None)):
                self.assertEqual(params[name].kind, inspect.Parameter.KEYWORD_ONLY)
                self.assertEqual(params[name].default, default)

    def test_05_factories(self):
        for fn, args, reason, code, retry in (
            (TextChatResult.completed, ("A",), "stop", None, False),
            (TextChatResult.failed, (), "length", "unknown_error", False),
            (TextChatResult.interrupted, (), "interrupted", "request_cancelled", True),
        ):
            r = fn(*args, finish_reason=reason, usage=USAGE)
            self.assertEqual((r.finish_reason, r.usage, r.public_error_code, r.retryable),
                             (reason, USAGE, code, retry))
            self.assertIsNone(fn(*args, usage=TextChatUsage()).usage)
            with self.assertRaises(TypeError):
                fn(*args, usage={})

    def test_06_match(self):
        self.assertEqual(TextChatResult.__match_args__, OLD)
        match TextChatResult(*ARGS, usage=USAGE):
            case TextChatResult(a, b, c, d, e, f):
                self.assertEqual((a, b, c, d, e, f), ARGS)
            case _:
                self.fail("old pattern")

    def test_07_equality_hash(self):
        r = TextChatResult(*ARGS)
        other = replace(r, finish_reason="length", usage=USAGE)
        self.assertEqual(r, other)
        self.assertNotEqual(r, replace(other, text="B"))
        for value in (r, other):
            with self.assertRaises(TypeError):
                hash(value)
        self.assertEqual(hash(replace(r, public_metadata=())), hash(replace(other, public_metadata=())))

    def test_08_serialization(self):
        r = TextChatResult(*ARGS, finish_reason="length", usage=USAGE)
        names = OLD + ("finish_reason", "usage")
        self.assertEqual(tuple(f.name for f in fields(r)), names)
        self.assertEqual(tuple(asdict(r)), names)
        self.assertEqual(asdict(r)["usage"], asdict(USAGE))
        self.assertEqual(astuple(r), ARGS + ("length", (0, 3, 9)))

    def test_09_legacy_extract(self):
        r = TextChatResult(*ARGS, usage=USAGE)
        self.assertEqual({k: getattr(r, k) for k in OLD}, dict(zip(OLD, ARGS)))

    def test_10_copy_replace_repr(self):
        r = TextChatResult(*ARGS, finish_reason="length", usage=USAGE)
        self.assertEqual(repr(r), repr(TextChatResult(*ARGS)))
        self.assertNotIn("usage=", repr(r))
        for value in (copy.copy(r), copy.deepcopy(r), replace(r)):
            self.assertEqual(asdict(value), asdict(r))
        self.assertIsNone(replace(r, usage=TextChatUsage()).usage)
        with self.assertRaises(TypeError):
            replace(r, usage=object())

    def test_11_frozen_slots(self):
        for obj, name in ((USAGE, "input_tokens"), (TextChatResult(*ARGS), "finish_reason")):
            self.assertFalse(hasattr(obj, "__dict__"))
            with self.assertRaises(FrozenInstanceError):
                setattr(obj, name, None)

    def test_12_zero_missing(self):
        for u in (TextChatUsage(0), TextChatUsage(None, 0), TextChatUsage(0, 0, 0)):
            self.assertIs(TextChatResult("failed", usage=u).usage, u)
        self.assertEqual(astuple(TextChatUsage()), (None, None, None))
        self.assertIsNone(TextChatResult("failed", usage=TextChatUsage()).usage)

    def test_13_invalid_usage(self):
        class Trap:
            def fail(self, *args):
                raise AssertionError("unsafe access")

            __getattribute__ = __repr__ = __str__ = __int__ = __bool__ = __lt__ = fail

        class Derived(int):
            pass

        for bad in (True, False, -1, 1.0, "2", Derived(2), Trap()):
            self.assertEqual(astuple(TextChatUsage(bad, 0, 1)), (None, 0, 1))
            self.assertEqual(astuple(TextChatUsage(1, bad, bad)), (1, None, None))
        for bad in (Trap(), "private", _TextUsage(1, 2, 3)):
            with self.assertRaises(TypeError) as exc:
                TextChatResult("failed", usage=bad)
            self.assertNotIn("private", str(exc.exception))

    def test_14_conversion(self):
        r = snapshot()
        reason, u = _public_observation(r)
        self.assertEqual((reason, u), ("stop", USAGE))
        self.assertIs(type(u), TextChatUsage)
        self.assertIsNot(u, r.usage)
        self.assertEqual(_public_observation(replace(r, usage=None)), ("stop", None))

    def test_15_no_raw_read(self):
        with patch("framework._text_generation_result._normalize_usage", side_effect=AssertionError):
            self.assertEqual(_public_observation(replace(snapshot(), usages=None)), ("stop", USAGE))
        self.assertEqual(_public_observation(None), ("unknown", None))


class CharacterTests(unittest.TestCase):
    def test_r1_dynamic_method_override(self):
        session = self.fake.session("openai")
        original = facade.TextChatSession.__getattribute__
        for target in ("ask", "ask_stream"):
            calls, lookups = [], []

            def dynamic(instance, text):
                calls.append((instance, text))
                return "dynamic" if target == "ask" else iter(["dyn", "amic"])

            def lookup(instance, name):
                if name in ("ask", "ask_stream"):
                    lookups.append(name)
                if name == target:
                    return MethodType(dynamic, instance)
                return original(instance, name)

            self.fake.completions.reset_mock()
            with self.subTest(target=target), patch.object(facade.TextChatSession, "__getattribute__", lookup):
                result = session.ask_result("q")
                self.assertEqual((result.text, result.outcome, result.finish_reason, result.usage,
                                  self.fake.completions.call_count),
                                 ("dynamic", "completed", "unknown", None, 0))
                self.assertEqual(calls, [(session, "q")])
                self.assertEqual(lookups, ["ask"] if target == "ask" else ["ask", "ask_stream"])

        self.fake.completions.reset_mock()
        self.fake.completions.return_value = [chat("standard", "length", prompt_tokens=7)]
        result = session.ask_result("q")
        self.assertEqual((result.text, result.finish_reason, result.usage),
                         ("standard", "length", TextChatUsage(7)))
        self.fake.completions.assert_called_once()
        self.fake.primary.assert_not_called()

    def setUp(self):
        self.fake = fixtures.AttemptTests()
        self.addCleanup(self.fake.doCleanups)
        self.fake.setUp()

    def direct(self, reason, expected, *, fail=False):
        for provider in ("openai", "google", "xai"):
            with self.subTest(provider=provider):
                if provider == "google":
                    send = self.fake.primary
                    chunk = google(total_token_count=7)
                    chunk.candidates[0].finish_reason = {"stop": "STOP", "length": "MAX_TOKENS"}.get(reason)
                else:
                    send = self.fake.completions
                    chunk = chat(reason=reason, total_tokens=7)
                send.return_value = fixtures.broken(chunk) if fail else [chunk]
                r = self.fake.session(provider).ask_result("q")
                self.assertEqual((r.outcome, r.text), ("failed", None) if fail else ("completed", "A"))
                self.assertEqual((r.finish_reason, r.usage), (expected, TextChatUsage(total_tokens=7)))
                self.assertFalse(self.fake.requests[-1].active)

    def test_16_stop(self):
        self.direct("stop", "stop")

    def test_17_length(self):
        self.direct("length", "length")

    def test_18_unknown(self):
        self.direct(None, "unknown")

    def test_19_refusal_filter(self):
        for expected in ("refused", "content_filter"):
            chunk = chat(reason="stop" if expected == "refused" else expected)
            if expected == "refused":
                chunk.choices[0].delta.refusal = "private"
            self.fake.completions.return_value = [chunk]
            r = self.fake.session("openai").ask_result("q")
            self.assertEqual((r.outcome, r.text, r.finish_reason), ("completed", "A", expected))

    def test_20_empty(self):
        for text in ("", "   "):
            self.fake.completions.return_value = [chat(text, total_tokens=0)]
            r = self.fake.session("openai").ask_result("q")
            self.assertEqual((r.outcome, r.public_error_code, r.retryable), ("failed", "empty_response", True))
            self.assertEqual((r.finish_reason, r.usage), ("stop", TextChatUsage(total_tokens=0)))

    def test_21_after_stop(self):
        self.direct("stop", "error", fail=True)

    def test_22_empty_choices(self):
        for provider in ("openai", "xai"):
            self.fake.completions.return_value = [chat(), NS(choices=[], usage=NS(prompt_tokens=2))]
            r = self.fake.session(provider).ask_result("q")
            self.assertEqual((r.outcome, r.finish_reason, r.usage), ("failed", "error", TextChatUsage(2)))
            self.assertEqual(self.fake.result.provider_finish_reason, "stop")

    def test_23_fallback(self):
        for b, reason, usage in ((chat("B", "length", completion_tokens=0), "length", TextChatUsage(None, 0)),
                                 (fixtures.chat("B"), "unknown", None)):
            self.fake.primary.return_value = fixtures.broken(google("A", prompt_token_count=88))
            self.fake.completions.return_value = [b]
            r = self.fake.session().ask_result("q")
            self.assertEqual((r.text, r.finish_reason, r.usage), ("AB", reason, usage))
        self.assertEqual((self.fake.primary.call_count, self.fake.completions.call_count), (2, 2))

    def test_24_closed(self):
        s = self.fake.session("openai")
        s.close()
        r = s.ask_result("q")
        self.assertEqual((r.public_error_code, r.retryable, r.finish_reason, r.usage),
                         ("session_closed", False, "error", None))
        self.fake.completions.assert_not_called()

    def test_25_legacy_contract(self):
        events = []
        s = self.fake.session("openai")
        s.on_realtime_event(lambda e: events.append(e.type.name))
        self.fake.completions.return_value = [chat("[happy] A ")]
        r = s.ask_result("q")
        self.assertEqual((r.text, r.public_metadata), ("A", {"boundary": "text_chat"}))
        self.assertEqual(events, ["TURN_STARTED", "RESPONSE_STARTED", "RESPONSE_DELTA",
                                  "RESPONSE_COMPLETED", "TURN_COMPLETED"])
        self.fake.completions.return_value = fixtures.broken()
        r = s.ask_result("q")
        self.assertEqual((r.public_error_code, r.safe_message, r.retryable),
                         ("provider_request_failed", "Text chat provider request failed.", True))
        self.assertEqual(r.public_metadata, {"boundary": "text_chat", "error_category": "unclassified",
                                            "stage_criticality": "critical", "failure_action": "fail_current_operation"})
        self.assertEqual(events[-1], "TURN_FAILED")

    def test_26_interleaved(self):
        a, b = self.fake.session("openai"), self.fake.session("xai")
        for s, chunks, reason, usage in (
            (a, [chat(prompt_tokens=1)], "stop", TextChatUsage(1)),
            (b, fixtures.broken(chat(prompt_tokens=2)), "error", TextChatUsage(2)),
            (a, [fixtures.chat("A")], "unknown", None),
            (b, [chat(reason="length")], "length", None),
        ):
            self.fake.completions.return_value = chunks
            r = s.ask_result("q")
            self.assertEqual((r.finish_reason, r.usage), (reason, usage))

    def test_27_parallel(self):
        barrier = Barrier(2)

        def generate(**kwargs):
            n = kwargs["max_completion_tokens"]
            yield chat("A", None, prompt_tokens=n)
            barrier.wait(timeout=5)
            yield chat(None, "stop" if n == 1000 else "length")

        self.fake.completions.side_effect = generate
        sessions = [self.fake.session("openai", n) for n in (1000, 8192)]
        with ThreadPoolExecutor(2) as pool:
            results = [pool.submit(s.ask_result, "q") for s in sessions]
            actual = [future.result(timeout=10) for future in results]
        self.assertEqual([(r.finish_reason, r.usage) for r in actual],
                         [("stop", TextChatUsage(1000)), ("length", TextChatUsage(8192))])

    def test_28_reentrant(self):
        s = self.fake.session("openai")
        self.fake.completions.side_effect = [[chat("A", "length", prompt_tokens=1)],
                                             [chat("B", "stop", prompt_tokens=2)]]
        nested = []

        def callback(event):
            if event.type.name == "RESPONSE_COMPLETED" and not nested:
                nested.append(None)
                nested[0] = s.ask_result("inner")

        s.on_realtime_event(callback)
        with ThreadPoolExecutor(1) as pool:
            outer = pool.submit(s.ask_result, "outer").result(timeout=10)
        self.assertEqual([(r.text, r.finish_reason, r.usage) for r in (outer, *nested)],
                         [("A", "length", TextChatUsage(1)), ("B", "stop", TextChatUsage(2))])

    def assert_legacy(self, session, expected):
        r = facade.TextChatSession.ask_result(session, "q")
        self.assertEqual((r.text, r.finish_reason, r.usage), (expected, "unknown", None))
        self.fake.completions.assert_not_called()

    def test_29_override_ask(self):
        class Custom(facade.TextChatSession):
            def ask(self, text):
                return "override"

        self.assert_legacy(object.__new__(Custom), "override")

    def test_30_override_stream(self):
        class Custom(facade.TextChatSession):
            def ask_stream(self, text):
                yield "custom"
                yield " stream"

        self.assert_legacy(object.__new__(Custom), "custom stream")

    def test_31_instance(self):
        s = self.fake.session("openai")
        s.ask = lambda text: "instance"
        self.assert_legacy(s, "instance")
        del s.ask
        s.ask_stream = lambda text: ["one", "two"]
        self.assert_legacy(s, "onetwo")

    def test_32_class_mock(self):
        s = self.fake.session("openai")
        with patch.object(facade.TextChatSession, "ask", lambda self, text: "class"):
            self.assert_legacy(s, "class")
        with patch.object(facade.TextChatSession, "ask_stream", return_value=["mock"]) as stream:
            self.assert_legacy(s, "mock")
            stream.assert_called_once_with("q")
        with patch.object(facade.TextChatSession, "ask", side_effect=InterruptedError("private")):
            r = s.ask_result("q")
            self.assertEqual((r.outcome, r.public_error_code, r.retryable, r.finish_reason, r.usage),
                             ("failed", "request_cancelled", True, "unknown", None))

    def test_33_unbound(self):
        fake = NS(ask=Mock(return_value=" old "))
        self.assert_legacy(fake, "old")
        fake.ask.assert_called_once_with("q")
        for response in (None, "  "):
            r = facade.TextChatSession.ask_result(NS(ask=lambda _: response), "q")
            self.assertEqual((r.public_error_code, r.finish_reason), ("empty_response", "unknown"))

    def test_34_response_shapes(self):
        for key in ("text", "message", "content"):
            self.assert_legacy(NS(ask=lambda _: NS(**{key: " legacy "})), "legacy")
        self.assert_legacy(NS(ask=lambda _: 42), "42")

        class Broken:
            @property
            def text(self):
                raise ValueError("conversion")

        with self.assertRaises(ValueError):
            facade.TextChatSession.ask_result(NS(ask=lambda _: Broken()), "q")

    def test_35_uninitialized_closed(self):
        s = object.__new__(facade.TextChatSession)
        s._fw_public_closed = True
        r = s.ask_result("q")
        self.assertEqual((r.outcome, r.public_error_code, r.finish_reason, r.usage),
                         ("failed", "session_closed", "error", None))

    def test_36_cancel_and_cleanup(self):
        s = self.fake.session("openai")
        held = []

        def cancel(event):
            if event.type.name == "RESPONSE_DELTA" and not held:
                held.append(self.fake.requests[-1].active)
                s.interrupt()

        s.on_realtime_event(cancel)
        self.fake.completions.return_value = [chat("A", None, prompt_tokens=3), chat("B")]
        r = s.ask_result("q")
        self.assertEqual(self.fake.result.state, "cancelled")
        held[0].gemini_chunk(google(total_token_count=99))
        self.assertEqual((r.outcome, r.text, r.finish_reason, r.usage),
                         ("completed", "A", "unknown", TextChatUsage(3)))
        self.assertFalse(s._generation_requests)

        original = _GenerationRequestContext.stream

        class Closing:
            def __init__(self, source):
                self.source = source

            def __iter__(self):
                return self.source

            def close(self):
                raise RuntimeError("private cleanup")

        def wrapped(req, engine, text):
            return Closing(original(req, engine, text))

        self.fake.completions.return_value = [chat(reason="length", total_tokens=8)]
        with patch.object(_GenerationRequestContext, "stream", wrapped):
            r = s.ask_result("q")
        self.assertEqual((r.outcome, r.finish_reason, r.usage),
                         ("failed", "length", TextChatUsage(total_tokens=8)))
        self.assertNotIn("private", repr(r))
        self.assertFalse(s._generation_requests)
        self.assertEqual(self.fake.completions.call_count, 2)

        emit = s._emit_realtime_event

        def fail_notification(kind, **kwargs):
            if kind.name == "RESPONSE_COMPLETED":
                raise RuntimeError("private notification")
            return emit(kind, **kwargs)

        with patch.object(s, "_emit_realtime_event", fail_notification):
            r = s.ask_result("q")
        self.assertEqual((r.outcome, r.finish_reason, r.usage),
                         ("failed", "length", TextChatUsage(total_tokens=8)))
        self.assertFalse(s._generation_requests)
        self.assertEqual(self.fake.completions.call_count, 3)


class RawPolicyTests(unittest.TestCase):
    def test_r1_raw_terminal_evidence_blocks_retry(self):
        timeout = PublicErrorClassification("timeout", "Timed out.", retryable=True)
        for state in ("completed", "failed"):
            for reason in ("refused", "content_filter", "length"):
                with self.subTest(state=state, reason=reason):
                    r = _raw_result(snapshot(reason, state), body=None, body_received=False,
                                    failure=timeout)
                    self.assertIsNone(r.text)
                    self.assertEqual(r.usage, USAGE)
                    self.check(r, "failed", "error", "timeout", False)

        transient = PublicErrorClassification("provider_unavailable", "Unavailable.", retryable=True)
        for body, received, incomplete, expected in (
            (None, False, False, True), (None, True, False, False),
            (" ", True, False, False), (None, False, True, False),
        ):
            with self.subTest(body=body, received=received, incomplete=incomplete):
                r = _raw_result(snapshot("unknown", "failed"), body=body, body_received=received,
                                incomplete=incomplete, failure=transient)
                self.check(r, "failed", "error", "provider_unavailable", expected)
        for flags in ({"closed": True, "interrupted": True}, {"interrupted": True}, {"reset": True}):
            with self.subTest(flags=flags):
                r = _raw_result(snapshot("length", "failed"), body=None, body_received=False,
                                failure=timeout, **flags)
                if flags.get("closed"):
                    self.check(r, "failed", "error", "session_closed")
                else:
                    self.check(r, "interrupted", "interrupted", "request_cancelled")

    def check(self, r, outcome, reason, code=None, retry=False):
        self.assertEqual((r.outcome, r.finish_reason, r.public_error_code, r.retryable),
                         (outcome, reason, code, retry))
        self.assertEqual(r.usage, USAGE)
        if outcome != "completed":
            self.assertIsNone(r.text)

    def test_37_stop(self):
        body = "  [happy]\r\n X \t\n"
        r = _raw_result(snapshot(), body=body, body_received=True)
        self.check(r, "completed", "stop")
        self.assertEqual(r.text, body)

    def test_38_blank(self):
        for body in (None, "", " \n\t"):
            self.check(_raw_result(snapshot(), body=body, body_received=bool(body)),
                       "failed", "stop", "empty_response")

    def test_39_length_json(self):
        self.check(_raw_result(snapshot("length"), body='{"complete":true}', body_received=True),
                   "failed", "length", "provider_request_failed")

    def test_40_filter_refusal(self):
        for reason, outcome in (("content_filter", "blocked"), ("refused", "rejected")):
            for body in (None, "stop"):
                self.check(_raw_result(snapshot(reason), body=body, body_received=bool(body)),
                           outcome, reason)

    def test_41_unknown(self):
        for evidence in ((), ("stop", "length"), ("tool_calls",)):
            with self.subTest(evidence=evidence):
                a = replace(snapshot("unknown"), finishes=evidence)
                self.check(_raw_result(a, body="stop", body_received=True),
                           "failed", "unknown", "provider_request_failed")

    def test_42_interrupt_reset(self):
        for flag in ("interrupted", "reset"):
            self.check(_raw_result(snapshot("refused", "failed"), body="A", body_received=True,
                                    **{flag: True}), "interrupted", "interrupted", "request_cancelled")
        self.check(_raw_result(snapshot(state="cancelled"), body=None, body_received=False),
                   "failed", "error", "provider_request_failed")
        self.assertTrue(TextChatResult.interrupted().retryable)

    def test_43_close_failure_priority(self):
        failure = PublicErrorClassification("timeout", "Timed out.", retryable=True)
        self.check(_raw_result(snapshot(state="failed"), body="A", body_received=True, closed=True,
                                interrupted=True, failure=failure), "failed", "error", "session_closed")
        for reason in ("stop", "content_filter", "refused", "length"):
            self.check(_raw_result(snapshot(reason), body="A", body_received=True, failure=failure),
                       "failed", "error", "timeout")
        self.check(_raw_result(snapshot(state="failed"), body=None, body_received=False),
                   "failed", "error", "provider_request_failed")

    def test_44_retryability(self):
        failure = PublicErrorClassification("provider_unavailable", "Unavailable.", retryable=True)
        for body, received, incomplete, retry in (
            (None, False, False, True), (" ", True, False, False),
            (None, True, False, False), ("A", False, False, False), (None, False, True, False),
        ):
            with self.subTest(body=body, received=received, incomplete=incomplete):
                r = _raw_result(snapshot(state="failed"), body=body, body_received=received,
                                incomplete=incomplete, failure=failure)
                self.check(r, "failed", "error", "provider_unavailable", retry)
        r = _raw_result(None, body=None, body_received=False)
        self.assertIsNone(r.usage)
        self.assertEqual((r.finish_reason, r.retryable), ("error", False))


class BoundaryTests(unittest.TestCase):
    def test_45_public_contract(self):
        self.assertEqual(tuple(framework.__all__), PUBLIC_API_NAMES)
        self.assertEqual(len(set(PUBLIC_API_NAMES)), 127)
        payload = "".join(f"{name}\n" for name in sorted(PUBLIC_API_NAMES)).encode()
        self.assertEqual(hashlib.sha256(payload).hexdigest(),
                         "4b0c5a17621879fac7bb9f82c85f1bb722ce36a46e534be1179b6ae3e985dbf0")
        for name in ("TextChatUsage", "TextChatFinishReason"):
            self.assertFalse(hasattr(framework, name))
        self.assertIs(framework.TextChatResult, TextChatResult)
        self.assertEqual((FRAMEWORK_SOURCE_VERSION, TEXT_CHAT_API_VERSION), ("6.0.0", "4.0"))
        self.assertEqual(tuple(f.name for f in fields(framework.TextChatSessionInfo)), (
            "preset", "character_name", "input_language_code", "output_language_code", "llm_mode",
            "provider", "model", "route_name", "api_version", "session_type", "supports_streaming",
            "supports_reset", "supports_interrupt", "supports_events", "supports_close",
            "supports_voice_input", "supports_voice_output", "supports_live2d"))
        for method, arg in (("ask", "text"), ("ask_stream", "text"), ("ask_result", "message")):
            fn = getattr(framework.TextChatSession, method)
            self.assertEqual(tuple(inspect.signature(fn).parameters), ("self", arg))
        self.assertTrue(inspect.isgeneratorfunction(framework.TextChatSession.ask_stream))

    def test_46_lazy_import(self):
        code = """
import sys
import framework
from framework.text_chat_result import TextChatUsage, TextChatFinishReason
from framework._text_result_policy import _raw_result
assert not set(sys.modules).intersection({'openai','google.genai','xai_sdk','config.secrets','dotenv'})
"""
        subprocess.run([sys.executable, "-B", "-c", code], check=True, timeout=20)

    def test_47_raw_disabled(self):
        fake = fixtures.AttemptTests()
        self.addCleanup(fake.doCleanups)
        fake.setUp()
        with patch("llm.factory._load_engine_class", side_effect=AssertionError("too late")) as load:
            for provider in ("openai", "google", "xai", None):
                with self.subTest(provider=provider), self.assertRaises(facade.FacadeProviderError):
                    framework.create_text_chat_session(provider=provider, response_mode="raw")
        load.assert_not_called()

    def test_48_no_resend_or_leak(self):
        fake = fixtures.AttemptTests()
        self.addCleanup(fake.doCleanups)
        fake.setUp()
        s = fake.session("openai")
        stream = s.ask_stream("q")
        fake.completions.assert_not_called()
        stream.close()
        fake.completions.return_value = fixtures.broken(chat("private-body", prompt_tokens=4))
        r = s.ask_result("private-input")
        self.assertEqual((r.outcome, r.finish_reason, r.usage), ("failed", "error", TextChatUsage(4)))
        self.assertNotIn("private", repr(asdict(r)))
        fake.completions.assert_called_once()
        fake.primary.assert_not_called()
