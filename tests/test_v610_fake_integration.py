"""Cross-contract v6.1 checks using real sessions and local SDK doubles."""

import itertools
import subprocess
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from types import SimpleNamespace as NS
from unittest.mock import patch

from framework import facade
from llm import factory
from tests import test_raw_direct_only as direct
from tests.test_raw_text_generation import Stream, chat, chunks, gem
from tests.test_raw_text_history import ENTRIES, MODELS, enabled, tail


class FakeIntegration(unittest.TestCase):
    def setUp(self):
        self.fx = direct.DirectOnlyTests()
        self.addCleanup(self.fx.doCleanups)
        self.fx.setUp()

    def test_positional_to_generation(self):
        for provider, options in itertools.product(
                MODELS, ({}, {"max_output_tokens": None}, {"max_output_tokens": 1000})):
            with self.subTest(provider=provider, options=options):
                s = facade.create_text_chat_session("text_chat", "demo", provider, MODELS[provider], **options)
                client = s._llm.client
                item = chat("Hi[smile]", "stop")
                if provider == "google":
                    item = gem(NS(text="Hi[smile]"), reason="STOP")
                    item.text = "Hi[smile]"
                client.response = Stream([item])
                self.assertEqual(s.ask("first"), "Hi")
                self.assertEqual(len(client.payloads), 1)
                self.assertIs(s._settings.max_output_tokens_explicit, options.get("max_output_tokens") == 1000)
                settings = client.payloads[0][1]
                if provider == "google":
                    self.assertEqual(settings[1]["max_output_tokens"], 1000)
                else:
                    self.assertEqual(settings["max_completion_tokens"], 1000)

    def test_mixed_sessions(self):
        for provider in MODELS:
            with self.subTest(provider=provider), patch.object(factory, "_generation_capabilities", enabled):
                normal = facade.create_text_chat_session(provider=provider)
                raw = self.fx.session(provider, max_output_tokens=8192)
                self.assertNotEqual(normal.session_id, raw.session_id)

                def turn(s, tag, index, barrier=None):
                    limit, count = (1000, 13) if s is normal else (8192, 29)
                    client = s._llm.client
                    text = tag + str(index)
                    if provider == "google":
                        packet = gem(NS(text=text), reason="MAX_TOKENS" if s is normal else "STOP")
                        packet.text = text
                        packet.usage_metadata = NS(total_token_count=count)
                    else:
                        packet = chat(text, "length" if s is normal else "stop")
                        packet.usage = NS(total_tokens=count)

                    def emit():
                        if barrier:
                            barrier.wait(timeout=10)
                        yield packet

                    client.response = Stream(emit())
                    result = s.ask_result("q" + text)
                    self.assertEqual((result.text, result.finish_reason, result.usage.total_tokens),
                                     (text, "length" if s is normal else "stop", count))
                    self.assertEqual(s._settings.max_output_tokens, limit)
                    self.assertEqual(len(client.payloads), index + 1)
                    records, settings = client.payloads[-1]
                    self.assertNotIn("raw-" if s is normal else "char-", repr(records))
                    if provider == "google":
                        self.assertEqual(settings[1]["max_output_tokens"], limit)
                    else:
                        self.assertEqual(settings["max_completion_tokens"], limit)
                    if index and (provider != "google" or s is raw):
                        self.assertIn(tag + str(index - 1), repr(records))

                turn(normal, "char-", 0)
                turn(raw, "raw-", 0)
                barrier = Barrier(2)
                with ThreadPoolExecutor(2) as pool:
                    jobs = [pool.submit(turn, s, tag, 1, barrier)
                            for s, tag in ((normal, "char-"), (raw, "raw-"))]
                    for job in jobs:
                        job.result(timeout=15)
                turn(raw, "raw-", 2)
                turn(normal, "char-", 2)
            with self.assertRaises(facade.FacadeProviderError):
                facade.create_text_chat_session(provider=provider, response_mode="raw")

    @patch.object(factory, "_generation_capabilities", enabled)
    def test_terminal_matrix(self):
        for p, entry, case in itertools.product(MODELS, ENTRIES, (
                "length", "filter", "blank", "interrupt", "missing", "conflict",
                "tool", "late", "unknown", "terminal_only")):
            with self.subTest(provider=p, entry=entry, case=case):
                s = self.fx.session(p)
                events, legacy = [], []
                s.on_realtime_event(lambda e: events.append(e.type.name))
                s.on_event(lambda e: legacy.append(e.type))
                google = p == "google"
                body, stop = chunks(p, [" " if case == "blank" else "[1]"])
                length = gem(reason="MAX_TOKENS") if google else chat(reason="length")
                tool = (gem(NS(function_call=NS(name="fn")), reason="STOP") if google
                        else chat(reason="stop", tool_calls=[NS(name="fn")]))
                items = {
                    "length": [body, length],
                    "filter": [body, gem(reason="SAFETY") if google else chat(reason="content_filter")],
                    "blank": [body, stop], "missing": [body], "tool": [body, tool],
                    "unknown": [body, gem(reason="FUTURE") if google else chat(reason="future")],
                    "conflict": [body, stop, length], "late": [body, stop, TimeoutError()],
                    "terminal_only": [stop, TimeoutError()],
                }

                def interrupted():
                    yield body
                    s.interrupt()
                    yield stop

                stream = Stream(interrupted() if case == "interrupt" else items[case])
                s._llm.client.response = stream
                with self.fx.measure(s, 1):
                    if entry == "ask_result":
                        r = s.ask_result("q")
                        expected = {
                            "length": ("failed", "length", "provider_request_failed"),
                            "filter": ("blocked", "content_filter", None),
                            "blank": ("failed", "stop", "empty_response"),
                            "interrupt": ("interrupted", "interrupted", "request_cancelled"),
                            "late": ("failed", "error", "timeout"),
                            "terminal_only": ("failed", "error", "timeout"),
                        }.get(case, ("failed", "unknown", "provider_request_failed"))
                        self.assertEqual((r.outcome, r.finish_reason, r.public_error_code), expected)
                        self.assertIsNone(r.text)
                        # A stop marker without any body does not suppress the
                        # pre-body timeout hint. Neither path permits a resend.
                        self.assertIs(r.retryable, case == "terminal_only")
                    else:
                        output = []
                        with self.assertRaises(facade.FacadeError):
                            if entry == "ask":
                                output.append(s.ask("q"))
                            else:
                                output.extend(s.ask_stream("q"))
                        self.assertFalse(output)
                stream.close.assert_called_once_with()
                self.assertEqual(s._raw_history, ())
                self.assertFalse(set(events) & {"RESPONSE_DELTA", "RESPONSE_COMPLETED", "TURN_COMPLETED"})
                self.assertFalse(set(legacy) & {"response_chunk", "response_completed"})

    @patch.object(factory, "_generation_capabilities", enabled)
    def test_every_split(self):
        for p, entry, i in itertools.product(MODELS, ENTRIES, range(4)):
            with self.subTest(provider=p, entry=entry, split=i):
                s = self.fx.session(p)
                body = " \n\u65e5[smile][1]\r\n "
                j = body.index("[1]") + i
                stream = Stream(chunks(p, [body[:j], body[j:]]))
                s._llm.client.response = stream
                with self.fx.measure(s, 1):
                    value = getattr(s, entry)("q")
                    if entry == "ask_stream":
                        self.assertEqual(next(value), body)
                        stream.close.assert_called_once_with()
                        self.assertEqual(list(value), [])
                    else:
                        self.assertEqual(value if entry == "ask" else value.text, body)
                stream.close.assert_called_once_with()
                self.assertEqual(s._raw_history, (("q", body),))

    @patch.object(factory, "_generation_capabilities", enabled)
    def test_reset_after_partial_failure(self):
        for p in MODELS:
            with self.subTest(provider=p):
                s = self.fx.session(p)
                events = []
                s.on_realtime_event(events.append)
                client = s._llm.client
                generations = []
                for i, text in enumerate(("first", "broken", "next", "fresh")):
                    if i == 3:
                        s.reset()
                    packets = chunks(p, [text])
                    if i == 0:
                        packets.append(tail(p, 17))
                    if i == 1:
                        packets[-1] = TimeoutError()
                    client.response = Stream(packets)
                    with self.fx.measure(s, 1):
                        r = s.ask_result("q" + text)
                    generations.append(events[-1].generation_id)
                    self.assertEqual(r.finish_reason, "error" if i == 1 else "stop")
                    self.assertEqual(r.text, None if i == 1 else text)
                    if i == 0:
                        self.assertEqual(r.usage.total_tokens, 17)
                    else:
                        self.assertIsNone(r.usage)
                    records = repr(client.payloads[-1][0])
                    if i == 2:
                        self.assertNotIn("broken", records)
                        self.assertIn("first", records)
                    if i == 3:
                        for old in ("first", "broken", "next"):
                            self.assertNotIn(old, records)
                        self.assertEqual(s._raw_history, (("qfresh", "fresh"),))
                self.assertNotIn(None, generations)
                self.assertEqual(len(set(generations)), 4)

    def test_luna_sdk_effort_control(self):
        # Run the pinned SDK separately from all Fake modules. The FW only
        # supports none. Replay its captured JSON with just effort changed.
        code = """
from contextlib import ExitStack
from tests.test_llm_sdk_serialization import Serialization, LUNA

def deny(*args, **kwargs):
    raise AssertionError("unexpected external access")

probe = Serialization()
with ExitStack() as stack:
    probe.install(stack, deny)
    for options, limit in (({}, 1000), (dict(max_output_tokens=8192), 8192)):
        session = probe.send(provider="openai", **options)
        probe.check_chat(LUNA, limit, "none")
        body = dict(probe.calls[0][-1], reasoning_effort="low")
        stream = session._llm.client.chat.completions.create(**body)
        try:
            probe.assertEqual(len(list(stream)), 1)
        finally:
            stream.close()
        probe.assertEqual(len(probe.calls), 2)
        probe.check_chat(LUNA, limit, "low")
        probe.assertEqual(probe.calls[1][-1], body)
"""
        subprocess.run([sys.executable, "-B", "-c", code], check=True, timeout=90)
