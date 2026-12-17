"""Offline finish evidence through the same fake transports as the 4a tests."""
import os
import subprocess
import sys
import unittest
from types import SimpleNamespace as NS

from tests import test_text_generation_attempts as fixtures


def chat(reason=None, text="A", **metadata):
    chunk = fixtures.chat(text, reason)
    vars(chunk.choices[0].delta).update(metadata)
    return chunk


def feedback(reason):
    return NS(candidates=[], prompt_feedback=NS(block_reason=reason), text=None)


class FinishTests(unittest.TestCase):
    def setUp(self):
        self.fake = fixtures.AttemptTests()
        self.addCleanup(self.fake.doCleanups)
        self.fake.setUp()

    def run_chunks(self, provider, *chunks):
        send = self.fake.primary if provider == "google" else self.fake.completions
        send.return_value = chunks
        self.fake.session(provider).ask_result("q")
        return self.fake.result

    def test_chat_mapping(self):
        for provider in ("openai", "xai"):
            for reason in ("stop", "length", "content_filter", "tool_calls", "function_call",
                           None, "STOP", "refused", "interrupted", "error"):
                with self.subTest(provider=provider, reason=reason):
                    expected = reason if reason in ("stop", "length", "content_filter") else "unknown"
                    result = self.run_chunks(provider, chat(reason))
                    self.assertEqual((result.state, result.finish_reason), ("completed", expected))

    def test_gemini_mapping(self):
        for expected, reasons in (
            ("stop", ["STOP"]), ("length", ["MAX_TOKENS"]),
            ("content_filter", ["SAFETY", "BLOCKLIST", "PROHIBITED_CONTENT", "SPII",
                                "RECITATION", "IMAGE_SAFETY", "IMAGE_PROHIBITED_CONTENT",
                                "IMAGE_RECITATION"]),
            ("unknown", [None, "FINISH_REASON_UNSPECIFIED", "LANGUAGE", "OTHER", "stop"]),
        ):
            for reason in reasons:
                with self.subTest(reason=reason):
                    r = self.run_chunks("google", fixtures.google("A", reason))
                    self.assertEqual(r.finish_reason, expected)

    def test_sdk_enums_locally(self):
        code = """
from google.genai.types import FinishReason, BlockedReason
from types import SimpleNamespace as NS
from framework._text_generation_result import _GenerationRequestContext, _GenerationAttempt
for finish, block, expected in (
    (FinishReason.STOP, None, 'stop'),
    (FinishReason.MAX_TOKENS, None, 'length'),
    (FinishReason.SPII, None, 'content_filter'),
    (None, BlockedReason.MODEL_ARMOR, 'content_filter'),
):
    req = _GenerationRequestContext(NS(session_id=None, turn_id=None, generation_id=None))
    req.active = a = _GenerationAttempt(req, 1, 'google', 'fake')
    a.gemini_chunk(NS(candidates=[NS(finish_reason=finish)] if finish else [],
                      prompt_feedback=NS(block_reason=block)))
    a.finish('completed')
    assert req.result.finish_reason == expected
"""
        env = {k: os.environ[k] for k in ("SystemRoot", "WINDIR", "TEMP", "TMP") if k in os.environ}
        env["PYTHON_DOTENV_DISABLED"] = "1"
        subprocess.run([sys.executable, "-B", "-c", code], check=True, env=env, timeout=30)

    def test_prompt_blocks_without_candidates(self):
        for reason in ("SAFETY", "BLOCKLIST", "PROHIBITED_CONTENT", "IMAGE_SAFETY",
                       "MODEL_ARMOR", "JAILBREAK"):
            r = self.run_chunks("google", feedback(reason))
            self.assertEqual(r.provider_finish_reason, "content_filter")
        for reason in ("OTHER", "BLOCKED_REASON_UNSPECIFIED", "unexpected"):
            r = self.run_chunks("google", feedback(reason), fixtures.google("A"))
            self.assertEqual(r.finish_reason, "unknown")

    def test_invalid_values(self):
        class Trap:
            def __str__(self):
                raise AssertionError("coercion")

            __repr__ = __str__

        for reason in (True, 1, [], {}, Trap()):
            r = self.run_chunks("openai", chat(reason), chat("stop"))
            self.assertEqual(r.finish_reason, "unknown")
            r = self.run_chunks("google", fixtures.google("A", reason))
            self.assertEqual(r.finish_reason, "unknown")

    def test_priority_both_orders(self):
        for first, second, expected in (
            (chat("stop"), chat("stop"), "stop"),
            (chat("stop"), chat("length"), "unknown"),
            (chat("stop"), chat("content_filter"), "content_filter"),
            (chat("stop"), chat(refusal="private"), "refused"),
            (chat(refusal="private"), chat("content_filter"), "content_filter"),
            (chat("stop"), chat("unexpected"), "unknown"),
            (chat("stop"), chat("tool_calls"), "unknown"),
            (chat("stop"), chat(), "stop"),
            (chat("length"), chat("length"), "length"),
        ):
            for pair in ((first, second), (second, first)):
                r = self.run_chunks("openai", *pair)
                self.assertEqual(r.finish_reason, expected)
                self.assertNotIn("private", str(r.finishes))
        r = self.run_chunks("google", fixtures.google("A", "FINISH_REASON_UNSPECIFIED"),
                            fixtures.google(None, "STOP"))
        self.assertEqual(r.finish_reason, "stop")

    def test_no_inference_from_text(self):
        for refusal in (None, "", True):
            r = self.run_chunks("xai", chat("stop", "I refuse", refusal=refusal))
            self.assertEqual(r.finish_reason, "stop")
        r = self.run_chunks("xai", chat("stop", None, refusal="explicit"))
        self.assertEqual(r.provider_finish_reason, "refused")

    def test_tool_delta(self):
        for field in ("tool_calls", "function_call"):
            r = self.run_chunks("xai", chat("stop", **{field: object()}))
            self.assertEqual(r.finish_reason, "unknown")

    def test_failure_after_stop(self):
        self.fake.completions.return_value = fixtures.broken(chat("stop"))
        public = self.fake.session("openai").ask_result("q")
        r = self.fake.result
        self.assertEqual((public.outcome, r.state, r.provider_finish_reason, r.finish_reason),
                         ("failed", "failed", "stop", "error"))
        self.fake.completions.assert_called_once()

    def test_cancel_and_late_observation(self):
        self.fake.primary.return_value = [fixtures.google("A"), fixtures.google("B")]
        stream = self.fake.session("google").ask_stream("q")
        self.assertEqual(next(stream), "A")
        attempt = self.fake.requests[-1].active
        stream.close()
        r = self.fake.result
        attempt.gemini_chunk(feedback("SAFETY"))
        self.assertIs(self.fake.result, r)
        self.assertEqual((r.state, r.provider_finish_reason, r.finish_reason),
                         ("cancelled", "stop", "unknown"))

    def test_fallback_isolation(self):
        self.fake.primary.return_value = fixtures.broken(fixtures.google("A", "SAFETY"))
        self.fake.completions.return_value = [chat("length", "B")]
        self.assertEqual(self.fake.session().ask("q"), "AB")
        r = self.fake.result
        self.assertEqual((r.number, r.body, r.finish_reason), (2, "B", "length"))
        self.fake.completions.assert_called_once()

    def test_requests_and_sessions(self):
        a, b = self.fake.session("openai"), self.fake.session("xai")
        for session, reason in ((a, "content_filter"), (b, "stop"), (a, None)):
            self.fake.completions.return_value = [chat(reason)]
            session.ask("q")
        self.assertEqual([q.result.finish_reason for q in self.fake.requests],
                         ["content_filter", "stop", "unknown"])

    def test_candidate_indices(self):
        for provider, field, first, other in (
            ("openai", "choices", chat("stop"), chat("content_filter")),
            ("xai", "choices", chat("stop"), chat("content_filter")),
            ("google", "candidates", fixtures.google("A"), fixtures.google("B", "SAFETY")),
        ):
            selected, ignored = getattr(first, field)[0], getattr(other, field)[0]
            selected.index, ignored.index = 0, 1
            self.assertEqual(self.run_chunks(provider, first, first).finish_reason, "stop")
            getattr(first, field).append(ignored)
            self.assertEqual(self.run_chunks(provider, first, first).finish_reason, "stop")
            with self.subTest(provider=provider):
                r = self.run_chunks(provider, first, other)
                self.assertEqual(r.finish_reason, "unknown")
                self.assertEqual(r.finishes, (selected.finish_reason,))

    def test_switch_is_sticky_even_without_text(self):
        for reason in ("stop", "length"):
            first, other = chat(reason), chat(None, None, refusal="private", tool_calls=[object()])
            other.choices[0].index = 1
            for chunks in ((first, other), (first, other, first)):
                r = self.run_chunks("openai", *chunks)
                self.assertEqual(r.finish_reason, "unknown")
                self.assertEqual(r.finishes, (reason,) * (len(chunks) - 1))

    def test_switch_priorities(self):
        other = chat("content_filter")
        other.choices[0].index = 1
        for first, expected in ((chat("content_filter"), "content_filter"),
                                (chat("stop", refusal="private"), "refused")):
            self.assertEqual(self.run_chunks("xai", first, other).finish_reason, expected)
        second = fixtures.google("B", "STOP")
        second.candidates[0].index = 1
        second.prompt_feedback = NS(block_reason="SAFETY")
        r = self.run_chunks("google", fixtures.google("A"), second)
        self.assertEqual(r.finish_reason, "content_filter")

    def test_switch_character_stream(self):
        for provider in ("openai", "xai", "google"):
            with self.subTest(provider=provider):
                if provider == "google":
                    a, b = fixtures.google("[happy]A"), fixtures.google("B", None)
                    b.candidates[0].index = 1
                    self.fake.primary.return_value = [a, b]
                else:
                    a, b = chat("stop", "[happy]A"), chat(None, "B")
                    b.choices[0].index = 1
                    self.fake.completions.return_value = [a, b]
                events = []
                s = self.fake.session(provider)
                s.on_realtime_event(lambda event: events.append(event.type.name))
                self.assertEqual(list(s.ask_stream("q")), ["A", "B"])
                self.assertEqual(events, ["TURN_STARTED", "RESPONSE_STARTED", "RESPONSE_DELTA",
                                          "RESPONSE_DELTA", "RESPONSE_COMPLETED", "TURN_COMPLETED"])
                self.assertEqual(self.fake.result.body, "[happy]AB")
                self.assertEqual(self.fake.result.finish_reason, "unknown")

    def test_gemini_function_parts(self):
        for reason, expected in (("STOP", "unknown"), ("SAFETY", "content_filter")):
            chunk = fixtures.google("A", reason)
            chunk.candidates[0].content = NS(parts=[NS(text="A"), NS(function_call=object())])
            self.assertEqual(self.run_chunks("google", chunk).finish_reason, expected)
        regular = fixtures.google("function_call()")
        regular.candidates[0].content = NS(parts=[NS(text=regular.text, function_call=None)])
        regular.candidates.append(chunk.candidates[0])
        self.assertEqual(self.run_chunks("google", regular).finish_reason, "stop")

    def test_gemini_tool_across_chunks(self):
        tool = fixtures.google(None, None)
        tool.candidates[0].content = NS(parts=[NS(function_call=NS(name="private"))])
        end = fixtures.google("A")
        for chunks in ((tool, end), (end, tool)):
            self.assertEqual(self.run_chunks("google", *chunks).finish_reason, "unknown")

    def test_gemini_tool_read_before_text(self):
        reads = []

        class Part:
            @property
            def function_call(self):
                reads.append("function_call")
                raise ValueError("private")

        class Chunk:
            candidates = [NS(finish_reason="STOP", content=NS(parts=[Part()]))]

            @property
            def text(self):
                reads.append("text")
                return "A"

        self.fake.primary.return_value = [Chunk()]
        self.assertEqual(self.fake.session().ask("q"), "A")
        self.fake.completions.assert_not_called()
        self.assertEqual(reads, ["function_call", "text"])

    def test_gemini_sdk_function_part(self):
        code = """
from google.genai import types
from types import SimpleNamespace as NS
from framework._text_generation_result import _GenerationRequestContext, _GenerationAttempt
call = types.FunctionCall(name='private', args={'key': 'private'})
content = types.Content(parts=[types.Part(function_call=call)])
candidate = types.Candidate(content=content, finish_reason=types.FinishReason.STOP)
req = _GenerationRequestContext(NS(session_id=None, turn_id=None, generation_id=None))
req.active = a = _GenerationAttempt(req, 1, 'google', 'fake')
a.gemini_chunk(types.GenerateContentResponse(candidates=[candidate]))
a.finish('completed')
assert req.result.finish_reason == 'unknown'
assert req.result.finishes == ('STOP',)
"""
        env = {k: os.environ[k] for k in ("SystemRoot", "WINDIR", "TEMP", "TMP") if k in os.environ}
        env["PYTHON_DOTENV_DISABLED"] = "1"
        subprocess.run([sys.executable, "-B", "-c", code], check=True, env=env, timeout=30)

    def test_chat_getter_failure_evidence(self):
        class Choice:
            finish_reason = "content_filter"

            @property
            def delta(self):
                reads.append("delta")
                if failing == "delta":
                    raise ValueError("private")
                return self

            @property
            def content(self):
                reads.append("content")
                raise ValueError("private")

        class Chunk:
            choices = [Choice()]

            @property
            def usage(self):
                reads.append("usage")
                return NS(total_tokens=4)

        for provider in ("openai", "xai"):
            for failing in ("delta", "content"):
                with self.subTest(provider=provider, failing=failing):
                    reads = []
                    self.fake.completions.return_value = [Chunk()]
                    public = self.fake.session(provider).ask_result("q")
                    r = self.fake.result
                    self.assertEqual((public.outcome, public.public_error_code),
                                     ("failed", "provider_request_failed"))
                    self.assertEqual((r.state, r.provider_finish_reason, r.finish_reason),
                                     ("failed", "content_filter", "error"))
                    self.assertEqual(dict(r.usages[0])["total_tokens"], 4)
                    self.assertCountEqual(reads, ["delta", "usage"] +
                                          (["content"] if failing == "content" else []))
        self.assertEqual(self.fake.completions.call_count, 4)

    def test_optional_metadata_failure(self):
        class Chunk:
            text = "A"
            candidates = [NS(finish_reason="STOP")]

            @property
            def prompt_feedback(self):
                raise ValueError("private")

        self.fake.primary.return_value = [Chunk()]
        self.assertEqual(self.fake.session().ask("q"), "A")
        self.assertEqual(self.fake.result.finish_reason, "stop")
        self.fake.completions.assert_not_called()

    def test_text_failure_after_metadata(self):
        reads = []

        class Chunk:
            candidates = [NS(finish_reason="STOP")]
            prompt_feedback = NS(block_reason="SAFETY")

            @property
            def usage_metadata(self):
                reads.append("usage")
                return NS(prompt_token_count=1)

            @property
            def text(self):
                reads.append("text")
                raise ValueError("private")

        r = self.run_chunks("google", Chunk())
        self.assertEqual(reads, ["usage", "text"])
        self.assertEqual((r.finishes, r.provider_finish_reason, r.finish_reason),
                         (("STOP",), "content_filter", "error"))

    def test_character_events_and_empty_choices(self):
        for provider in ("openai", "xai"):
            events = []
            s = self.fake.session(provider)
            s.on_realtime_event(lambda e: events.append(e.type.name))
            self.fake.completions.return_value = [chat("stop", "[happy]A"), NS(choices=[])]
            self.assertEqual(s.ask_result("q").outcome, "failed")
            self.assertEqual(events, ["TURN_STARTED", "RESPONSE_STARTED", "RESPONSE_DELTA",
                                      "TURN_FAILED"])
            self.assertEqual(self.fake.result.finish_reason, "error")
        self.assertEqual(self.fake.completions.call_count, 2)
