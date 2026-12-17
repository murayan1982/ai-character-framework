"""Offline usage contracts, including the provider streams and attempt boundary."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import FrozenInstanceError, fields
from threading import Barrier
from types import SimpleNamespace as NS
import unittest

import framework
from framework._text_usage import _TextUsage, _normalize_usage
from framework.public_api import PUBLIC_API_NAMES
from framework.text_chat_result import TextChatResult
from tests import test_text_generation_attempts as fixtures


def chat(text="A", reason="stop", **counts):
    chunk = fixtures.chat(text, reason)
    chunk.usage = NS(**counts)
    return chunk


def google(text="A", **counts):
    chunk = fixtures.google(text)
    chunk.usage_metadata = NS(**counts)
    return chunk


class UsageTests(unittest.TestCase):
    def test_provider_fields(self):
        chat_fields = (("prompt_tokens", 3), ("completion_tokens", 5), ("total_tokens", 9))
        gemini_fields = (("prompt_token_count", 4), ("candidates_token_count", 6),
                         ("total_token_count", 11))
        for provider in ("openai", "xai", "google", None, "other"):
            with self.subTest(provider=provider):
                expected = {"openai": _TextUsage(3, 5, 9), "xai": _TextUsage(3, 5, 9),
                            "google": _TextUsage(4, 6, 11)}.get(provider)
                self.assertEqual(_normalize_usage(provider, (chat_fields + gemini_fields,)), expected)

    def test_missing_partial_and_zero(self):
        self.assertIsNone(_normalize_usage("openai", ()))
        for mask in range(8):
            values = tuple(0 if mask & bit else None for bit in (1, 2, 4))
            raw = tuple(zip(("prompt_tokens", "completion_tokens", "total_tokens"), values))
            with self.subTest(mask=mask):
                self.assertEqual(_normalize_usage("openai", (raw,)),
                                 _TextUsage(*values) if mask else None)
        self.assertEqual(_normalize_usage("openai", ((("total_tokens", 77),),)),
                         _TextUsage(None, None, 77))

    def test_strict_integer_only(self):
        class Trap:
            def fail(self, *args):
                raise AssertionError("unexpected conversion or comparison")

            __int__ = __bool__ = __str__ = __repr__ = __eq__ = __ge__ = __lt__ = fail

        class Derived(int):
            __ge__ = Trap.fail

        for bad in (-1, True, False, 0.0, 3.5, "12", Derived(4), Trap(), {}, []):
            self.assertIsNone(_normalize_usage("xai", ((("prompt_tokens", bad),),)))
        huge = 1 << 4096
        self.assertEqual(_normalize_usage("xai", ((("prompt_tokens", huge),),)),
                         _TextUsage(huge, None, None))

    def test_last_valid_per_field(self):
        observations = (
            (("prompt_tokens", 100), ("total_tokens", None)),
            (("completion_tokens", 20), ("total_tokens", 120)),
            (("completion_tokens", 50), ("total_tokens", None), ("prompt_tokens", -1)),
            (("prompt_tokens", False), ("completion_tokens", "0"), ("total_tokens", 1.0)),
        )
        self.assertEqual(_normalize_usage("openai", observations), _TextUsage(100, 50, 120))
        update = (("prompt_tokens", 0), ("completion_tokens", 2), ("total_tokens", 1))
        self.assertEqual(_normalize_usage("openai", observations + (update,)), _TextUsage(0, 2, 1))

    def test_ignore_extra_counters(self):
        extras = (("thoughts_token_count", 99), ("cached_content_token_count", 50),
                  ("reasoning_tokens", 12), ("unused", 123))
        for provider in ("google", "openai", "xai"):
            self.assertIsNone(_normalize_usage(provider, (extras,)))
        self.assertEqual(_normalize_usage("google", (extras + (("candidates_token_count", 6),),)),
                         _TextUsage(None, 6, None))


class StreamUsageTests(unittest.TestCase):
    def setUp(self):
        self.fake = fixtures.AttemptTests()
        self.addCleanup(self.fake.doCleanups)
        self.fake.setUp()

    def test_three_providers_and_textless_end(self):
        for provider in ("openai", "xai", "google"):
            with self.subTest(provider=provider):
                if provider == "google":
                    self.fake.primary.return_value = [
                        google("[happy]A", prompt_token_count=8),
                        google(None, candidates_token_count=0, total_token_count=17)]
                else:
                    self.fake.completions.return_value = [
                        chat("[happy]A", None, prompt_tokens=8),
                        chat(None, completion_tokens=0, total_tokens=17)]
                s = self.fake.session(provider)
                events = []
                s.on_realtime_event(lambda event: events.append(event.type.name))
                self.assertEqual(s.ask("q"), "A")
                self.assertEqual(events, ["TURN_STARTED", "RESPONSE_STARTED", "RESPONSE_DELTA",
                                          "RESPONSE_COMPLETED", "TURN_COMPLETED"])
                r = self.fake.result
                self.assertEqual((r.state, r.finish_reason, r.body), ("completed", "stop", "[happy]A"))
                self.assertEqual(r.usage, _TextUsage(8, 0, 17))
                self.assertEqual(len(r.usages), 2)

    def test_fallback_only_final_attempt(self):
        for final, expected in ((fixtures.chat("B"), None),
                                (chat("B", completion_tokens=5), _TextUsage(None, 5, None))):
            self.fake.primary.return_value = fixtures.broken(
                google("A", prompt_token_count=5, candidates_token_count=8, total_token_count=13))
            self.fake.completions.return_value = [final]
            self.assertEqual(self.fake.session().ask("q"), "AB")
            r = self.fake.result
            self.assertEqual((r.number, r.body, r.usage), (2, "B", expected))
        self.assertEqual((self.fake.primary.call_count, self.fake.completions.call_count), (2, 2))

    def test_interleaved_requests(self):
        a, b = self.fake.session("xai"), self.fake.session("openai")
        for session, value in ((a, 8), (b, 3), (a, None), (b, 0)):
            self.fake.completions.return_value = [chat(total_tokens=value)]
            session.ask("q")
        self.assertEqual([q.result.usage for q in self.fake.requests], [
            _TextUsage(None, None, 8), _TextUsage(None, None, 3), None, _TextUsage(None, None, 0)])

    def test_parallel_sessions(self):
        barrier = Barrier(2)

        def generate(**kwargs):
            n = kwargs["max_completion_tokens"]
            yield chat("A", None, prompt_tokens=n)
            barrier.wait(timeout=5)
            yield chat(None, completion_tokens=n + 1)

        self.fake.completions.side_effect = generate
        sessions = [self.fake.session("openai", n) for n in (1000, 8192)]
        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(list(pool.map(lambda s: s.ask("q"), sessions)), ["A", "A"])
        results = {q.session_id: q.result.usage for q in self.fake.requests}
        for session, n in zip(sessions, (1000, 8192)):
            self.assertEqual(results[session.session_id], _TextUsage(n, n + 1, None))

    def test_frozen_snapshot_and_late_observation(self):
        first = google(prompt_token_count=3)
        self.fake.primary.return_value = [first]
        stream = self.fake.session("google").ask_stream("q")
        self.assertEqual(next(stream), "A")
        attempt = self.fake.requests[-1].active
        self.assertEqual(list(stream), [])
        r = self.fake.result
        first.usage_metadata.prompt_token_count = 88
        attempt.gemini_chunk(google(total_token_count=99))
        self.assertEqual(r.usage, _TextUsage(3, None, None))
        self.assertEqual(dict(r.usages[0])["prompt_token_count"], 3)
        self.assertIs(r, self.fake.result)
        self.assertFalse(hasattr(r.usage, "__dict__"))
        with self.assertRaises(FrozenInstanceError):
            r.usage.input_tokens = 42

    def test_legacy_engine(self):
        s = self.fake.session("openai")
        s._llm = NS(ask_stream=lambda text: [("old", [])], provider_name="openai")
        self.assertEqual(s.ask("q"), "old")
        self.assertIsNone(self.fake.result.usage)

    def test_summary_is_not_generation(self):
        self.fake.summary.return_value = google("summary", total_token_count=900)
        s = self.fake.session("google")
        for _ in range(11):
            s.ask("q")
        self.fake.summary.assert_called_once()
        self.assertEqual(len(self.fake.requests), 11)
        for q in self.fake.requests:
            self.assertEqual(q.result.usage, _TextUsage(7, None, None))

    def test_empty_choices_preserves_failure_and_usage(self):
        for provider in ("openai", "xai"):
            self.fake.completions.return_value = [
                chat(prompt_tokens=4), NS(choices=[], usage=NS(completion_tokens=0, total_tokens=4))]
            public = self.fake.session(provider).ask_result("q")
            r = self.fake.result
            self.assertEqual((public.outcome, public.public_error_code), ("failed", "provider_request_failed"))
            self.assertEqual((r.state, r.provider_finish_reason, r.finish_reason), ("failed", "stop", "error"))
            self.assertEqual(r.usage, _TextUsage(4, 0, 4))
        self.assertEqual(self.fake.completions.call_count, 2)

    def test_sdk_failure_after_stop(self):
        self.fake.completions.return_value = fixtures.broken(chat(total_tokens=5))
        self.assertEqual(self.fake.session("openai").ask_result("q").outcome, "failed")
        r = self.fake.result
        self.assertEqual((r.provider_finish_reason, r.finish_reason, r.usage),
                         ("stop", "error", _TextUsage(None, None, 5)))

    def test_cancelled_cutoff(self):
        self.fake.primary.return_value = [google(total_token_count=4), google(total_token_count=20)]
        stream = self.fake.session("google").ask_stream("q")
        self.assertEqual(next(stream), "A")
        attempt = self.fake.requests[-1].active
        stream.close()
        attempt.gemini_chunk(google(total_token_count=50))
        r = self.fake.result
        self.assertEqual((r.state, r.finish_reason, r.usage),
                         ("cancelled", "unknown", _TextUsage(None, None, 4)))

    def test_metadata_exceptions_read_once(self):
        reads = []

        class Counts:
            prompt_token_count = 5
            total_token_count = 9

            @property
            def candidates_token_count(self):
                reads.append("field")
                raise RuntimeError("private")

        class Chunk:
            candidates = [NS(finish_reason="STOP")]

            @property
            def text(self):
                reads.append("text")
                return "A"

            @property
            def usage_metadata(self):
                reads.append("usage")
                if missing:
                    raise RuntimeError("private")
                return Counts()

        for missing in (True, False):
            reads.clear()
            self.fake.primary.return_value = [Chunk()]
            self.assertEqual(self.fake.session().ask("q"), "A")
            self.assertEqual(self.fake.result.usage, None if missing else _TextUsage(5, None, 9))
            self.assertEqual(reads, ["usage", "text"] if missing else ["usage", "field", "text"])
        self.fake.completions.assert_not_called()

    def test_candidate_switch_preserves_attempt_usage(self):
        second = chat("B", "content_filter", completion_tokens=3)
        second.choices[0].index = 1
        self.fake.completions.return_value = [chat(prompt_tokens=10), second]
        self.assertEqual(self.fake.session("xai").ask("q"), "AB")
        r = self.fake.result
        self.assertEqual((r.finish_reason, r.usage), ("unknown", _TextUsage(10, 3, None)))

    def test_public_surface(self):
        self.assertEqual(len(PUBLIC_API_NAMES), 127)
        self.assertEqual(tuple(framework.__all__), PUBLIC_API_NAMES)
        self.assertEqual(tuple(f.name for f in fields(TextChatResult)), (
            "outcome", "text", "public_error_code", "safe_message", "retryable", "public_metadata",
            "finish_reason", "usage"))
