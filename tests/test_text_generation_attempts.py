import socket
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from dataclasses import FrozenInstanceError, fields
from threading import Barrier
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch

import framework
from framework import facade
from framework._text_generation_result import _GenerationRequestContext
from framework.text_chat_result import TextChatResult
from llm.openai_engine import OpenAIEngine


def chat(text, reason=None):
    return NS(choices=[NS(delta=NS(content=text), finish_reason=reason)])


def google(text, reason="STOP"):
    return NS(text=text, candidates=[NS(finish_reason=reason)],
              usage_metadata=NS(prompt_token_count=7))


def broken(*chunks):
    yield from chunks
    raise RuntimeError("fake-private-error")


class AttemptTests(unittest.TestCase):
    def setUp(self):
        self.requests = []
        self.network = Mock(side_effect=AssertionError("offline"))
        self.completions = Mock(return_value=[chat("second")])
        self.primary = Mock(return_value=[google("first")])
        self.summary = Mock(return_value=google("summary", "SUMMARY"))
        sdk = NS(send_message_stream=self.primary, send_message=self.summary)
        client = NS(chats=NS(create=lambda **kw: sdk))
        compat = NS(chat=NS(completions=NS(create=self.completions)))
        config = NS(app_preset="text_chat", character_name="demo",
                    input_language_code="ja", output_language_code="en")

        def capture(turn):
            request = _GenerationRequestContext(turn)
            self.requests.append(request)
            return request

        self.addCleanup(self.network.assert_not_called)
        for scope in (
            patch.object(socket, "getaddrinfo", self.network),
            patch.object(socket.socket, "connect", self.network),
            patch.dict(sys.modules, {
                "config.secrets": NS(OPENAI_API_KEY="fake", GOOGLE_API_KEY="fake", XAI_API_KEY="fake"),
                "openai": NS(OpenAI=lambda **kw: compat),
                "google": NS(genai=NS(Client=lambda **kw: client)),
            }),
            patch.object(facade, "_load_facade_config", return_value=config),
            patch.object(facade, "_build_system_instruction", return_value="system"),
            patch.object(facade, "_GenerationRequestContext", capture),
        ):
            scope.start()
            self.addCleanup(scope.stop)

    def session(self, provider=None, limit=None):
        return framework.create_text_chat_session(provider=provider, max_output_tokens=limit)

    @property
    def result(self):
        return self.requests[-1].result

    def test_01_entries(self):
        s = self.session("google")
        self.assertEqual(s.ask("a"), "first")
        self.assertEqual(s.ask_result("b").text, "first")
        self.assertEqual(list(s.ask_stream("c")), ["first"])
        self.assertEqual(len(self.requests), 3)
        self.assertEqual(len({r.turn_id for r in self.requests}), 3)
        self.assertEqual(len({r.generation_id for r in self.requests}), 3)
        self.assertEqual({r.session_id for r in self.requests}, {s.session_id})
        self.assertFalse(s._generation_requests)

    def test_02_direct(self):
        self.primary.return_value = [google("[happy]A"), google("B")]
        self.completions.return_value = [
            chat("[happy]A"), chat("B"), chat(None, "stop"),
            NS(choices=chat(None).choices, usage=NS(total_tokens=0)),
        ]
        for provider in ("openai", "google", "xai"):
            s = self.session(provider)
            self.assertEqual(s.ask("q"), "AB")
            r = self.result
            self.assertEqual((r.number, r.provider, r.model), (1, provider, s.info.model))
            self.assertEqual((r.state, r.body), ("completed", "[happy]AB"))
            if provider == "google":
                self.assertEqual(r.finishes, ("STOP", "STOP"))
                self.assertEqual(dict(r.usages[-1])["prompt_token_count"], 7)
            else:
                self.assertEqual(r.finishes, ("stop",))
                self.assertEqual(dict(r.usages[-1])["total_tokens"], 0)
            with self.assertRaises(FrozenInstanceError):
                r.body = "changed"

    def test_03_primary(self):
        self.assertEqual(self.session().ask("q"), "first")
        self.assertEqual((self.result.provider, self.result.number), ("google", 1))
        self.completions.assert_not_called()

    def test_04_before_body(self):
        self.primary.return_value = broken(google(None))
        self.assertEqual(self.session().ask("q"), "second")
        self.assertEqual((self.result.number, self.result.provider), (2, "xai"))
        self.assertEqual(self.result.state, "completed")

    def test_05_after_body(self):
        self.primary.return_value = broken(google("[sad]first"))
        self.completions.return_value = [chat("[happy]second", "stop")]
        stream = self.session().ask_stream("q")
        self.assertEqual(next(stream), "first")
        old = self.requests[-1].active
        self.assertEqual(list(stream), ["second"])
        old.gemini_chunk(google("late"), "late")
        old.finish("failed")
        r = self.result
        self.assertEqual((r.number, r.state, r.body), (2, "completed", "[happy]second"))
        self.assertEqual((r.finishes, r.usages), (("stop",), ()))

    def test_06_missing(self):
        self.primary.return_value = broken(google("partial"))
        self.assertEqual(self.session().ask("q"), "partialsecond")
        self.assertEqual((self.result.finishes, self.result.usages), ((), ()))

    def test_07_both_fail(self):
        self.primary.return_value = broken(google("partial"))
        self.completions.return_value = broken(chat("last"))
        self.assertEqual(self.session().ask_result("q").outcome, "failed")
        r = self.result
        self.assertEqual((r.number, r.state, r.body, r.usages), (2, "failed", "last", ()))
        self.assertEqual((self.primary.call_count, self.completions.call_count), (1, 1))

    def test_08_sequential(self):
        s = self.session("google")
        self.primary.side_effect = [[google("ok")], broken(), [NS(text="again")]]
        for state, body in (("completed", "ok"), ("failed", ""), ("completed", "again")):
            s.ask_result("q")
            self.assertEqual((self.result.state, self.result.body), (state, body))
            if body != "ok":
                self.assertEqual((self.result.finishes, self.result.usages), ((), ()))
        self.assertEqual(self.requests[0].result.body, "ok")

    def test_09_alternating(self):
        a, b = self.session("google", 1000), self.session("xai", 8192)
        for s in (a, b, a, b):
            s.ask("q")
            self.assertEqual(self.result.session_id, s.session_id)
            self.assertEqual(self.result.body, "first" if s is a else "second")
        self.assertEqual(self.completions.call_args.kwargs["max_completion_tokens"], 8192)

    def test_10_parallel(self):
        barrier = Barrier(2)

        def generate(**kw):
            n = kw["max_completion_tokens"]
            barrier.wait(timeout=5)
            return [chat(str(n), str(n)), NS(choices=chat(None).choices, usage=NS(total_tokens=n))]

        self.completions.side_effect = generate
        sessions = [self.session("openai", n) for n in (1000, 8192)]
        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(list(pool.map(lambda s: s.ask("q"), sessions)), ["1000", "8192"])
        results = {r.session_id: r.result for r in self.requests}
        for s, n in zip(sessions, (1000, 8192)):
            r = results[s.session_id]
            self.assertEqual((r.body, r.finishes), (str(n), (str(n),)))
            self.assertEqual(dict(r.usages[0])["total_tokens"], n)

    def test_11_reset(self):
        s = self.session("google")
        s.ask("q")
        first = self.result
        s.reset()
        self.primary.return_value = [NS(text="new")]
        s.ask("q")
        self.assertNotEqual(self.result.generation_id, first.generation_id)
        self.assertEqual((self.result.body, self.result.finishes, self.result.usages), ("new", (), ()))

    def test_12_late(self):
        for action in ("reset", "close"):
            s = self.session("google")
            stream = s.ask_stream("q")
            next(stream)
            request = self.requests[-1]
            old = request.active
            getattr(s, action)()
            self.assertIsNone(request.active)
            self.assertEqual(request.result.state, "cancelled")
            if action == "reset":
                s.ask("again")
            old.gemini_chunk(google("late"), "late")
            stream.close()
            self.assertEqual(request.result.body, "first")
            self.assertEqual(self.result.body, "first")

    def test_13_release(self):
        s = self.session("google")
        stream = s.ask_stream("q")
        next(stream)
        stream.close()
        self.assertEqual(self.result.state, "cancelled")
        self.primary.return_value = broken()
        with self.assertRaises(RuntimeError):
            s.ask("q")
        self.assertEqual(self.result.state, "failed")
        self.assertFalse(s._generation_requests)
        self.assertTrue(all(r.active is None for r in self.requests))

    def test_14_legacy(self):
        class Legacy(OpenAIEngine):
            def ask_stream(self, text):
                yield "old", []

        s = self.session("openai")
        for engine in (Legacy("sys", "old"), NS(ask_stream=lambda text: [("old", [])])):
            s._llm = engine
            self.assertEqual(s.ask("q"), "old")
            self.assertEqual((self.result.finishes, self.result.usages), ((), ()))
        self.completions.assert_not_called()

    def test_15_summary(self):
        s = self.session("google")
        for _ in range(11):
            self.assertEqual(s.ask("q"), "first")
        self.summary.assert_called_once()
        self.assertEqual(len(self.requests), 11)
        self.assertEqual((self.result.number, self.result.body), (1, "first"))
        self.assertEqual((self.result.finishes, len(self.result.usages)), (("STOP",), 1))

    def test_16_sdk_retries(self):
        attempts = []
        transport = Mock(side_effect=[TimeoutError(), TimeoutError(), [chat("ok")]])

        def sdk(**kw):
            for _ in range(3):
                attempts.append(self.requests[-1].active)
                try:
                    return transport()
                except TimeoutError:
                    continue
            raise AssertionError("retry budget exhausted")

        self.completions.side_effect = sdk
        self.assertEqual(self.session("xai").ask("q"), "ok")
        self.completions.assert_called_once()
        self.assertEqual(transport.call_count, 3)
        self.assertIsNotNone(attempts[0])
        self.assertEqual(len(set(attempts)), 1)
        self.assertEqual(self.result.number, 1)

    def test_17_public(self):
        self.assertEqual(len(framework.__all__), 127)
        self.assertEqual(tuple(f.name for f in fields(TextChatResult)), (
            "outcome", "text", "public_error_code", "safe_message", "retryable", "public_metadata",
            "finish_reason", "usage"))
        s = self.session("google")
        events = []
        s.on_realtime_event(events.append)
        s.ask_result("q")
        self.assertEqual([e.type.name for e in events], [
            "TURN_STARTED", "RESPONSE_STARTED", "RESPONSE_DELTA", "RESPONSE_COMPLETED",
            "TURN_COMPLETED"])
        self.assertEqual(events[0].turn_id, self.result.turn_id)
        self.assertEqual(events[0].generation_id, self.result.generation_id)

    def test_18_private(self):
        self.primary.return_value = broken(google("fake-private-body"))
        public = self.session("google").ask_result("fake-private-input")
        self.assertEqual(public.outcome, "failed")
        for obj in (self.requests[-1], self.result, public):
            self.assertNotIn("fake-private", repr(obj))
        self.network.assert_not_called()

    def empty_choices(self, provider):
        self.completions.return_value = [
            chat("partial"), NS(choices=[], usage=NS(total_tokens=0))]
        s = self.session(provider)
        events = []
        s.on_realtime_event(lambda e: events.append(e.type.name))
        result = s.ask_result("q")
        self.assertEqual((result.outcome, result.text, result.public_error_code),
                         ("failed", None, "provider_request_failed"))
        self.assertEqual(events, ["TURN_STARTED", "RESPONSE_STARTED", "RESPONSE_DELTA",
                                  "TURN_FAILED"])
        self.completions.assert_called_once()
        self.primary.assert_not_called()
        self.assertEqual((self.result.state, self.result.body), ("failed", "partial"))
        self.assertEqual(dict(self.result.usages[-1])["total_tokens"], 0)

    def test_r1_01_openai(self):
        self.empty_choices("openai")

    def test_r1_02_grok(self):
        self.empty_choices("xai")
        self.completions.reset_mock()
        self.primary.return_value = broken()
        result = self.session().ask_result("q")
        self.assertEqual((result.outcome, result.public_error_code), ("failed", "provider_request_failed"))
        self.assertEqual((self.primary.call_count, self.completions.call_count), (1, 1))
        self.assertEqual((self.result.provider, self.result.number, self.result.state), ("xai", 2, "failed"))

    def test_r1_03_fallback(self):
        from llm.fallback_llm import FallbackLLM

        for provider in ("openai", "xai"):
            for prefix in ("", "partial"):
                with self.subTest(provider=provider, prefix=prefix):
                    self.completions.reset_mock()
                    self.primary.reset_mock()
                    empty = NS(choices=[], usage=NS(total_tokens=7))
                    self.completions.return_value = [chat(prefix), empty] if prefix else [empty]
                    s = self.session(provider)
                    s._llm = FallbackLLM(s._llm, self.session("google")._llm)
                    result = s.ask_result("q")
                    self.assertEqual((result.outcome, result.text), ("completed", prefix + "first"))
                    self.assertEqual((self.completions.call_count, self.primary.call_count), (1, 1))
                    r = self.result
                    self.assertEqual((r.provider, r.number, r.body), ("google", 2, "first"))
                    self.assertEqual(len(r.usages), 1)
                    self.assertIsNone(dict(r.usages[0])["total_token_count"])

        barrier = Barrier(2)

        def partial(**kw):
            n = kw["max_completion_tokens"]
            barrier.wait(timeout=5)
            return [chat(str(n), str(n)), NS(choices=[], usage=NS(total_tokens=n))]

        self.completions.side_effect = partial
        sessions = [self.session("openai", n) for n in (1000, 8192)]
        with ThreadPoolExecutor(2) as pool:
            outcomes = list(pool.map(lambda s: s.ask_result("q").outcome, sessions))
        self.assertEqual(outcomes, ["failed", "failed"])
        results = {r.session_id: r.result for r in self.requests}
        for s, n in zip(sessions, (1000, 8192)):
            r = results[s.session_id]
            self.assertEqual((r.body, r.finishes), (str(n), (str(n),)))
            self.assertEqual(dict(r.usages[0])["total_tokens"], n)

    def legacy_stream(self):
        def generate():
            try:
                for part in ("one", "two", "three"):
                    yield part, []
            finally:
                raise RuntimeError("legacy cleanup")

        # Retain the iterator so that only explicit close delegation can close it.
        source = generate()
        self.addCleanup(self.assertRaisesRegex, RuntimeError, "legacy cleanup", source.close)
        s = self.session("google")
        s._llm = NS(ask_stream=lambda text: source)
        events = []
        s.on_realtime_event(lambda e: events.append(e.type.name))
        stream = s.ask_stream("q")
        self.assertEqual(next(stream), "one")
        return s, stream, events

    def test_r1_04_close(self):
        s, stream, events = self.legacy_stream()
        self.assertIsNone(stream.close())
        self.assertEqual(events, ["TURN_STARTED", "RESPONSE_STARTED", "RESPONSE_DELTA"])
        self.assertFalse(s._generation_requests)

    def test_r1_05_interrupt(self):
        s, stream, events = self.legacy_stream()
        self.assertTrue(s.interrupt())
        self.assertEqual(list(stream), [])
        self.assertEqual(events, ["TURN_STARTED", "RESPONSE_STARTED", "RESPONSE_DELTA",
                                  "INTERRUPT_REQUESTED", "TURN_INTERRUPTED"])
        self.assertEqual(self.result.state, "cancelled")

    def test_r1_06_release(self):
        s, stream, events = self.legacy_stream()
        s.close()
        self.assertEqual(list(stream), [])
        self.assertEqual(events, ["TURN_STARTED", "RESPONSE_STARTED", "RESPONSE_DELTA",
                                  "SESSION_CLOSED"])
        self.assertFalse(s._generation_requests)
        self.assertIsNone(self.requests[-1].active)
        self.assertEqual(self.result.state, "cancelled")

    def test_r1_07_generation_error(self):
        s = self.session("google")
        s._llm = NS(ask_stream=lambda text: broken(("partial", [])))
        with self.assertRaisesRegex(RuntimeError, "fake-private-error"):
            s.ask("q")
        result = s.ask_result("q")
        self.assertEqual((result.outcome, result.public_error_code),
                         ("failed", "provider_request_failed"))
        self.assertFalse(s._generation_requests)
        self.assertEqual([r.result.state for r in self.requests], ["failed", "failed"])

    def check_release(self, role, action, fail=False):
        from llm.fallback_llm import FallbackLLM

        from contextlib import redirect_stderr, redirect_stdout
        from io import StringIO

        output = StringIO()
        calls, released, held, events, ignored = [], [], [], [], []
        active = "F" if role == "fallback" else "P"

        def generate(name):
            try:
                if name != active:
                    raise ValueError("generation")
                for part in ("one", "two", "three"):
                    yield part, []
            finally:
                released.append(name)
                if fail and name == active:
                    raise RuntimeError("private cleanup")

        def start(name):
            calls.append(name)
            source = generate(name)
            held.append(source)
            return source

        p = NS(ask_stream=lambda text: start("P"), provider_name="primary")
        f = NS(ask_stream=lambda text: start("F"), provider_name="fallback")
        s = self.session("google")
        s._llm = p if role == "direct" else FallbackLLM(p, f)
        s.on_realtime_event(lambda e: events.append(e.type.name))
        expected = ["TURN_STARTED", "RESPONSE_STARTED", "RESPONSE_DELTA"]
        stream = s.ask_stream("q")
        try:
            with (patch.object(sys, "unraisablehook", lambda err: ignored.append(err.exc_type)),
                  redirect_stdout(output), redirect_stderr(output)):
                self.assertEqual(next(stream), "one")
                if action == "close":
                    self.assertIsNone(stream.close())
                else:
                    if action == "interrupt":
                        self.assertTrue(s.interrupt())
                        expected.extend(["INTERRUPT_REQUESTED", "TURN_INTERRUPTED"])
                    else:
                        s.close()
                        expected.append("SESSION_CLOSED")
                    self.assertEqual(list(stream), [])
                self.assertEqual(events, expected)
                self.assertEqual(calls, ["P", "F"] if active == "F" else ["P"])
                self.assertEqual(released, [] if role == "direct" else calls)
                self.assertEqual(ignored, [])
                self.assertNotIn("private cleanup", output.getvalue())
                self.assertFalse(s._generation_requests)
                self.assertIsNone(self.requests[-1].active)
                self.assertEqual((self.result.number, self.result.state), (len(calls), "cancelled"))
        finally:
            for source in held:
                try:
                    source.close()
                except RuntimeError as exc:
                    self.assertTrue(fail and str(exc) == "private cleanup")

    def test_r2_01_direct(self):
        for action in ("close", "interrupt", "session_close"):
            self.check_release("direct", action)

    def test_r2_02_primary_close(self):
        self.check_release("primary", "close")

    def test_r2_03_primary_stop(self):
        for action in ("interrupt", "session_close"):
            self.check_release("primary", action)

    def test_r2_04_fallback_close(self):
        self.check_release("fallback", "close")

    def test_r2_05_fallback_stop(self):
        for action in ("interrupt", "session_close"):
            self.check_release("fallback", action)

    def test_r2_06_cleanup_error(self):
        for role in ("direct", "primary", "fallback"):
            for action in ("close", "interrupt", "session_close"):
                with self.subTest(role=role, action=action):
                    self.check_release(role, action, fail=True)

    def test_r2_07_generation_and_isolation(self):
        from llm.fallback_llm import FallbackLLM

        s = self.session()
        self.primary.return_value = broken(google("first"))
        fallback = Mock(return_value=broken(("last", [])))
        s._llm = FallbackLLM(s._llm.primary, NS(ask_stream=fallback, provider_name="legacy"))
        stream = s.ask_stream("q")
        self.assertEqual(next(stream), "first")
        old = self.requests[-1].active
        self.assertEqual(next(stream), "last")
        old.gemini_chunk(google("late"), "late")
        with self.assertRaisesRegex(RuntimeError, "fake-private-error"):
            next(stream)
        r = self.result
        self.assertEqual((r.number, r.provider, r.state), (2, "legacy", "failed"))
        self.assertEqual((r.body, r.finishes, r.usages), ("", (), ()))
        self.assertIsNone(self.requests[-1].active)
        self.assertFalse(s._generation_requests)
        self.primary.assert_called_once()
        fallback.assert_called_once()
