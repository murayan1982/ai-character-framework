"""Direct raw trials against real FW engines and offline SDK doubles only."""

import io
import logging
import socket
import subprocess
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import fields, replace
from threading import Barrier, Event
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch

import framework
from config.calibration import LLM_TEMPERATURE
from framework import facade
from framework._raw_text_buffer import _RawTextBuffer
from framework._text_generation_result import _RawRequest
from framework.public_api import PUBLIC_API_NAMES
from framework.text_chat_result import TextChatResult, TextChatUsage
from framework.text_generation_settings import TextGenerationSettings
from framework.version import FRAMEWORK_SOURCE_VERSION, TEXT_CHAT_API_VERSION
from llm import factory
from llm.openai_engine import OpenAIEngine


L = 16777216
TAIL = "\u3042\U0001f600\r\n"
BODY = " \t[smile][1]\\\r\n\u65e5\u672c\u3000e\u0301\U0001f600 "
PROVIDERS = ("openai", "google", "xai")
CAPABILITY = factory._generation_capabilities


def enabled(provider, model):
    return CAPABILITY(provider, model)._replace(raw=True)


def chat(text=None, reason=None, index=0, **delta):
    return NS(choices=[NS(index=index, finish_reason=reason, delta=NS(content=text, **delta))])


def gem(*parts, reason=None, index=0):
    return NS(candidates=[NS(index=index, finish_reason=reason, content=NS(parts=parts))])


def chunks(provider, parts):
    if provider == "google":
        return [gem(NS(text=p)) for p in parts] + [gem(reason="STOP")]
    return [chat(p) for p in parts] + [chat(reason="stop")]


class Stream:
    def __init__(self, items, cleanup=None):
        self.items = iter(items)
        self.close = Mock(side_effect=cleanup)

    def __iter__(self):
        return self

    def __next__(self):
        value = next(self.items)
        if isinstance(value, Exception):
            raise value
        return value


class ReadOnce:
    def __init__(self, **values):
        self.values = values
        self.reads = []

    def __getattr__(self, key):
        if key not in self.values:
            raise AttributeError(key)
        self.reads.append(key)
        if self.reads.count(key) > 1:
            raise AssertionError("duplicate field read")
        value = self.values[key]
        if isinstance(value, Exception):
            raise value
        return value


class RawTests(unittest.TestCase):
    def setUp(self):
        self.requests = []
        requests = self.requests

        class Capture(_RawRequest):
            def __init__(self, turn):
                super().__init__(turn)
                requests.append(self)

        self.net = Mock(side_effect=AssertionError("network"))
        self.send = Mock()
        self.summary = Mock(side_effect=AssertionError("summary"))
        self.create = Mock(side_effect=lambda **kw: NS(
            send_message_stream=self.send, send_message=self.summary))
        google = NS(chats=NS(create=self.create))
        compat = NS(chat=NS(completions=NS(create=self.send)))
        cfg = NS(app_preset="text_chat", character_name="demo",
                 input_language_code="ja", output_language_code="en")
        for trap in (self.net, self.summary):
            self.addCleanup(trap.assert_not_called)
        for scope in (
            patch.object(socket, "getaddrinfo", self.net),
            patch.object(socket.socket, "connect", self.net),
            patch.dict(sys.modules, {
                "config.secrets": NS(OPENAI_API_KEY="fake", GOOGLE_API_KEY="fake", XAI_API_KEY="fake"),
                "openai": NS(OpenAI=lambda **kw: compat),
                "google": NS(genai=NS(Client=lambda **kw: google)),
            }),
            patch.object(facade, "_load_facade_config", return_value=cfg),
            patch.object(facade, "_build_system_instruction", return_value="system"),
            patch.object(facade, "_RawRequest", Capture),
        ):
            scope.start()
            self.addCleanup(scope.stop)
        self.cap = patch.object(factory, "_generation_capabilities", enabled)
        self.cap.start()
        self.addCleanup(self.cap.stop)

    def session(self, provider="openai", **kwargs):
        return framework.create_text_chat_session(
            provider=provider, response_mode="raw", max_output_tokens=8192, **kwargs)

    def run_one(self, items, provider="openai", *, cleanup=None, method="ask_result"):
        s = self.session(provider)
        before = getattr(s._llm, "history", None)
        original = [dict(x) for x in before] if before is not None else None
        old_chat = getattr(s._llm, "chat", None)
        self.events, self.legacy = [], []
        s.on_realtime_event(self.events.append)
        s.on_event(self.legacy.append)
        self.stream = Stream(items, cleanup)
        self.send.reset_mock()
        self.send.return_value = self.stream
        count = len(self.requests)
        try:
            output = getattr(s, method)(" q ")
            return list(output) if method == "ask_stream" else output
        finally:
            self.assertEqual(len(self.requests), count + 1)
            self.assertEqual(self.requests[-1]._count, 1)
            self.assertIsNone(self.requests[-1].active)
            self.assertFalse(s._generation_requests)
            self.assertEqual(s._state, "idle")
            self.assertEqual(getattr(s._llm, "history", None), original)
            self.assertIs(getattr(s._llm, "chat", None), old_chat)
            self.send.assert_called_once()
            self.stream.close.assert_called_once_with()

    def failed(self, items, reason="error", code="provider_request_failed",
               provider="openai", outcome="failed", **kwargs):
        result = self.run_one(items, provider, **kwargs)
        self.assertEqual((result.outcome, result.finish_reason, result.public_error_code,
                          result.text, result.retryable), (outcome, reason, code, None, False))
        self.assertEqual(self.requests[-1].result.body, "")
        self.assertEqual([e.type.name for e in self.events],
                         ["TURN_STARTED", "RESPONSE_STARTED", "TURN_FAILED"])
        self.assertEqual([e.type for e in self.legacy], ["response_started", "error"])
        return result

    def preserve(self, parts):
        expected = "".join(parts)
        for provider in PROVIDERS:
            with self.subTest(provider=provider):
                result = self.run_one(chunks(provider, parts), provider)
                self.assertEqual((result.outcome, result.text, result.finish_reason),
                                 ("completed", expected, "stop"))

    def test_01_openai(self):
        result = self.run_one(chunks("openai", [BODY]))
        self.assertEqual(result.text, BODY)
        self.send.assert_called_once_with(
            model="gpt-6-luna", stream=True, reasoning_effort="none", max_completion_tokens=8192,
            messages=[dict(role="system", content="system"), dict(role="user", content=" q ")])

    def test_01_grok(self):
        result = self.run_one(chunks("xai", [BODY]), "xai")
        self.assertEqual(result.text, BODY)
        self.send.assert_called_once_with(
            model="grok-4.3", stream=True, temperature=LLM_TEMPERATURE,
            max_completion_tokens=8192, reasoning_effort="none",
            messages=[dict(role="system", content="system"), dict(role="user", content=" q ")])

    def test_01_google(self):
        s = self.session("google")
        engine = s._llm
        engine.current_mood = "demo"
        original = engine.chat
        original.send_message_stream = Mock(side_effect=AssertionError("shared chat"))
        self.send.return_value = chunks("google", [BODY])
        self.assertEqual(s.ask(" q "), BODY)
        self.assertIs(engine.chat, original)
        self.assertEqual((engine.turn_count, engine.current_mood), (0, "demo"))
        self.assertEqual(self.create.call_count, 2)
        self.create.assert_called_with(model=engine.model_name, config=dict(
            system_instruction="system", temperature=LLM_TEMPERATURE, max_output_tokens=8192))
        self.send.assert_called_once_with(" q ")

    def test_02_tags(self):
        self.preserve(["[smile]", "[angry] [not a tag]"])

    def test_02_json(self):
        self.preserve(['[1, "[2]", {"x":"\\\\n"}]'])

    def test_02_whitespace(self):
        self.preserve(["\t \r\n", BODY, "\n\u3000 "])

    def test_02_literal(self):
        self.preserve(["None"])
        self.preserve(["refusal: tool_calls()"])

    def test_03_every_boundary(self):
        for i in range(len(BODY) + 1):
            with self.subTest(i=i):
                self.preserve([BODY[:i], BODY[i:]])

    def test_03_characters(self):
        self.preserve(list(BODY))

    def test_03_empty_chunks(self):
        self.preserve(["", "a", "", " b", ""])

    def test_04_terminal_usage(self):
        for p in ("openai", "xai"):
            r = self.run_one([NS(choices=[]), chat("a"), NS(choices=[
                NS(delta=None, finish_reason="stop")]),
                NS(choices=[], usage=NS(prompt_tokens=0, completion_tokens=2))], p)
            self.assertEqual((r.text, r.usage), ("a", TextChatUsage(0, 2, None)))

    def test_04_google_usage(self):
        r = self.run_one([gem(NS(text="a")), NS(candidates=[NS(finish_reason="STOP")]),
                          NS(usage_metadata=NS(candidates_token_count=0))], "google")
        self.assertEqual((r.text, r.usage), ("a", TextChatUsage(None, 0, None)))

    def test_04_prompt_block(self):
        self.failed([NS(candidates=[], prompt_feedback=NS(block_reason="SAFETY"))],
                    "content_filter", None, "google", "blocked")

    def test_04_partial_counters(self):
        r = self.run_one([chat("x", "stop"),
                          NS(choices=[], usage=NS(total_tokens=9, prompt_tokens=3)),
                          NS(choices=[], usage=NS(total_tokens=True, prompt_tokens=0))])
        self.assertEqual(r.usage, TextChatUsage(0, None, 9))

    def test_04_single_reads(self):
        delta = ReadOnce(content="x")
        choice = ReadOnce(delta=delta, finish_reason="stop", index=0)
        chunk = ReadOnce(usage=NS(total_tokens=7), choices=[choice])
        self.assertEqual(self.run_one([chunk]).text, "x")
        self.assertEqual(chunk.reads, ["usage", "choices"])
        self.assertEqual(choice.reads, ["finish_reason", "index", "delta"])
        content = ReadOnce(parts=[ReadOnce(text="x")])
        first = ReadOnce(content=content, finish_reason="STOP")
        google = ReadOnce(usage_metadata=None, candidates=[first])
        self.assertEqual(self.run_one([google], "google").text, "x")
        self.assertEqual(google.reads, ["usage_metadata", "candidates"])
        self.assertEqual(content.reads, ["parts"])

    def test_04_getter_failures(self):
        exc = RuntimeError("private")
        for p, name, reason, candidates in (
            ("openai", "choices", "length", [ReadOnce(finish_reason="length", delta=exc)]),
            ("xai", "choices", "stop", [NS(finish_reason="stop", delta=ReadOnce(content=exc))]),
            ("google", "candidates", "length", [
                NS(finish_reason="MAX_TOKENS", content=ReadOnce(parts=exc))]),
            ("google", "candidates", "stop", [ReadOnce(finish_reason="STOP", content=exc)]),
            ("google", "candidates", "unknown", exc),
            ("openai", "choices", "unknown", exc),
        ):
            with self.subTest(provider=p, field=name, reason=reason):
                chunk = ReadOnce(usage=NS(total_tokens=4), usage_metadata=NS(total_token_count=4),
                                 **{name: candidates})
                r = self.failed([chunk], provider=p)
                self.assertEqual(r.usage.total_tokens, 4)
                self.assertEqual(self.requests[-1].result.provider_finish_reason, reason)

    def test_05_length(self):
        self.failed([chat("[1]", "length")], "length")
        self.failed([gem(NS(text="[1]")), gem(reason="MAX_TOKENS")], "length", provider="google")

    def test_05_refused(self):
        self.failed([chat("ignored", "stop", refusal="private")], "refused", None,
                    outcome="rejected")

    def test_05_filters(self):
        self.failed([chat("x", "stop"), chat(reason="content_filter")],
                    "content_filter", None, outcome="blocked")

    def test_05_ambiguous(self):
        for endings in ([], ["unexpected"], ["stop", "length"], ["length", "stop"]):
            self.failed([chat("x")] + [chat(reason=r) for r in endings], "unknown")

    def test_05_tool(self):
        self.failed([chat("x", "stop", tool_calls=[NS(arguments="private")])], "unknown")
        self.failed([gem(NS(text="x"), NS(function_call=NS(name="private")), reason="STOP")],
                    "unknown", provider="google")

    def test_05_indices(self):
        for index in (1, -1, True, "0"):
            self.failed([chat("x"), chat("foreign", index=index), chat(reason="stop")], "unknown")
        self.failed([chat("bad", "stop", -1)], "unknown")
        first = chat("x", "stop")
        first.choices.extend(chat("foreign", "length", 1, refusal="secret").choices)
        self.assertEqual(self.run_one([first]).text, "x")

    def test_05_google_parts(self):
        chunk = gem(NS(thought=True, text="hidden"), NS(text=" A"), NS(inline_data=b"data"),
                    NS(text="B", thought_signature=b"sig"), reason="STOP")
        chunk.candidates.extend(gem(NS(function_call="secret"), index=1).candidates)
        chunk.text = "not the chosen body"
        self.assertEqual(self.run_one([chunk], "google").text, " AB")
        self.failed([gem(NS(text="a")), gem(NS(text="b"), index=1), gem(reason="STOP")],
                    "unknown", provider="google")

    def test_05_empty(self):
        for value in ("", None, " \t\r\n\u3000"):
            self.failed([chat(value, "stop")], "stop", "empty_response")

    def test_05_late_error(self):
        r = self.failed([chat("x"), chat(reason="stop"), NS(choices=[], usage=NS(total_tokens=3)),
                         ConnectionError("private")], code="provider_unavailable")
        self.assertEqual(r.usage.total_tokens, 3)
        self.assertEqual(self.requests[-1].result.provider_finish_reason, "stop")
        for provider in ("google", "xai"):
            self.failed(chunks(provider, ["x"]) + [TimeoutError("private")],
                        provider=provider, code="timeout")

    def test_05_retry(self):
        r = self.run_one([ConnectionError()])
        self.assertTrue(r.retryable)
        for chunk in (chat(" "), chat(reason="length"), chat(refusal="no"),
                      chat(reason="content_filter")):
            self.failed([chunk, ConnectionError()], code="provider_unavailable")

    def boundary(self, offset, split):
        prefix = "a" * (L - 9 + offset)
        parts = [prefix, TAIL] if split else [prefix + TAIL]
        self.assertEqual(sum(len(p.encode()) for p in parts), L + offset)
        data = chunks("openai", parts)
        if offset > 0:
            self.failed(data)
        else:
            result = self.run_one(data)
            self.assertEqual(result.text, prefix + TAIL)

    def test_06_single_boundary(self):
        for i in (-1, 0, 1):
            with self.subTest(offset=i):
                self.boundary(i, False)

    def test_06_split_boundary(self):
        for i in (-1, 0, 1):
            with self.subTest(offset=i):
                self.boundary(i, True)

    def test_06_multibyte(self):
        self.failed([chat("a" * (L - 3)), chat("\U0001f600", "stop")])

    def test_06_huge(self):
        self.failed([chat("x" * (L + 1), "stop")])
        self.failed([chat(" " * L, "stop")], "stop", "empty_response")

    def test_06_fragments(self):
        buf = _RawTextBuffer()
        for _ in range(20000):
            buf.append("")
            buf.append("x")
        self.assertIsInstance(buf._data, bytearray)
        self.assertEqual(buf.take(), "x" * 20000)
        buf.append("ignored")
        self.assertEqual(len(buf._data), 0)
        self.assertTrue(buf.body_received)

    def test_07_overflow_cleanup(self):
        seen = []

        def close():
            attempt = self.requests[-1].active
            seen.append((attempt.buffer.body_received, attempt.buffer.overflow,
                         len(attempt.buffer._data), len(attempt._parts)))
            raise TimeoutError("private")

        r = self.failed([NS(choices=[], usage=NS(total_tokens=8)), chat("x"),
                         chat("y" * L), chat(reason="stop")], cleanup=close)
        self.assertEqual(seen, [(True, True, 0, 0)])
        self.assertEqual(r.usage.total_tokens, 8)

    def test_07_invalid_body(self):
        for value in ("\ud800", 0, False, b"x", NS()):
            self.failed([chat("x"), chat(value, "stop")], cleanup=PermissionError())
            self.failed([gem(NS(text=value), reason="STOP")], provider="google")

    def test_07_structure(self):
        for chunk in (NS(), NS(choices=None), NS(choices={}), NS(choices=[None])):
            self.failed([chat("x", "stop"), chunk])
        self.failed([gem(NS(text="x"), reason="STOP"),
                     NS(candidates=[NS(content=NS(parts=3))])], provider="google")

    def test_07_malformed_records(self):
        for chunk in (NS(choices=[123]), NS(choices=[NS(delta={})]), NS(choices=[object()])):
            self.failed([chat("x", "stop"), chunk])
        self.failed([gem(NS(text="x"), reason="STOP"), gem(7)], provider="google")

    def test_07_original_error(self):
        r = self.run_one([PermissionError("original")], cleanup=TimeoutError("later"))
        self.assertEqual(r.public_error_code, "authentication_required")
        self.assertFalse(r.retryable)

    def test_08_success_entries(self):
        for p in PROVIDERS:
            for method in ("ask", "ask_stream", "ask_result"):
                with self.subTest(provider=p, method=method):
                    out = self.run_one(chunks(p, [BODY]), p, method=method)
                    if method == "ask_result":
                        out = out.text
                    self.assertEqual(out, [BODY] if method == "ask_stream" else BODY)

    def test_08_failed_entries(self):
        for p in PROVIDERS:
            for method in ("ask", "ask_stream", "ask_result"):
                data = chunks(p, ["x"])[:-1]
                if method == "ask_result":
                    self.failed(data, "unknown", provider=p)
                else:
                    with self.assertRaises(facade.FacadeError):
                        self.run_one(data, p, method=method)
                    self.assertEqual([e.type for e in self.legacy], ["response_started", "error"])

    def test_08_history_copy(self):
        s = self.session()
        s._llm.history.append({"role": "user", "content": [{"text": "before"}]})
        self.send.return_value = chunks("openai", ["ok"])
        self.assertEqual(s.ask("q"), "ok")
        sent = self.send.call_args.kwargs["messages"]
        system = {"role": "system", "content": "system"}
        first = {"role": "user", "content": "q"}
        answer = {"role": "assistant", "content": "ok"}
        self.assertEqual(sent, [system, first])
        self.assertEqual(s.ask("again"), "ok")
        restored = self.send.call_args.kwargs["messages"]
        second = {"role": "user", "content": "again"}
        self.assertEqual(restored, [system, first, answer, second])
        restored[1]["content"] = "changed"
        restored.clear()
        self.assertEqual(sent, [system, first])
        self.assertEqual(s.ask("q"), "ok")
        self.assertEqual(self.send.call_args.kwargs["messages"],
                         [system, first, answer, second, answer, first])
        self.assertEqual(self.send.call_count, 3)
        self.assertEqual(s._llm.history[1]["content"][0]["text"], "before")
        self.assertEqual(len(s._llm.history), 2)
        self.assertEqual(s._llm.history[0], system)

    def test_09_events(self):
        r = self.run_one(chunks("openai", ["x", BODY]))
        self.assertEqual([e.type.name for e in self.events], [
            "TURN_STARTED", "RESPONSE_STARTED", "RESPONSE_DELTA",
            "RESPONSE_COMPLETED", "TURN_COMPLETED"])
        self.assertEqual(self.events[2].payload.delta_index, 0)
        self.assertIs(self.events[2].payload.text, r.text)
        self.assertIs(self.events[3].payload.text, r.text)
        self.assertEqual([e.type for e in self.legacy],
                         ["response_started", "response_chunk", "response_completed"])
        self.assertEqual(self.legacy[1].data["chunk"], r.text)

    def test_09_first_next(self):
        s = self.session()
        order = []
        s.on_realtime_event(lambda e: order.append(e.type.name))
        self.send.return_value = Stream([chat("x", "stop")], lambda: order.append("close"))
        it = s.ask_stream("q")
        self.send.assert_not_called()
        self.assertEqual(next(it), "x")
        self.assertEqual(order[-4:], ["close", "RESPONSE_DELTA", "RESPONSE_COMPLETED",
                                      "TURN_COMPLETED"])
        self.assertFalse(s._generation_requests)
        self.assertIsNone(s._active_realtime_turn_context)
        self.assertEqual(s._state, "idle")
        it.close()
        self.send.return_value.close.assert_called_once()

    def test_09_cleanup_failure(self):
        r = self.failed([chat("x", "stop"), NS(choices=[], usage=NS(total_tokens=0))],
                        code="timeout", cleanup=TimeoutError("private"))
        self.assertEqual(r.usage.total_tokens, 0)

    def test_10_classification(self):
        for item, reason, outcome in ((chat(refusal="no"), "refused", "rejected"),
                                      (chat(reason="content_filter"), "content_filter", "blocked")):
            self.failed([item], reason, None, outcome=outcome)
            self.assertEqual(self.events[-1].public_error_code.name, "REJECTED")
            self.assertEqual(self.legacy[-1].data["public_error_code"], "provider_request_failed")
        self.failed([chat(" ", "stop")], "stop", "empty_response")
        self.assertEqual(self.events[-1].public_error_code.name, "PROVIDER_ERROR")

    def test_10_diagnostics(self):
        output = io.StringIO()
        handler = logging.StreamHandler(output)
        logging.getLogger().addHandler(handler)
        self.addCleanup(logging.getLogger().removeHandler, handler)
        secret = "synthetic-secret-marker"
        with redirect_stdout(output), redirect_stderr(output):
            for method in ("ask", "ask_stream", "ask_result"):
                try:
                    r = self.run_one([chat(secret), RuntimeError(secret)], method=method)
                except facade.FacadeError as exc:
                    self.assertNotEqual(method, "ask_result")
                    self.assertIsNone(exc.__context__)
                    self.assertIsNone(exc.__cause__)
                    self.assertNotIn(secret, str(exc))
                else:
                    self.assertEqual(method, "ask_result")
                    self.assertIsNone(r.text)
                    self.assertNotIn(secret, repr([getattr(r, f.name) for f in fields(r)]))
                self.assertNotIn(secret, repr((self.events, self.legacy, self.requests[-1].result)))
            refusal = self.failed([chat(secret, "stop", refusal=secret)], "refused", None,
                                  outcome="rejected")
            self.assertNotIn(secret, repr((self.events, self.legacy, refusal.public_metadata)))
            trap = Mock(side_effect=AssertionError("repr"))
            payload = type("Unknown", (), {"__repr__": trap, "__str__": trap})()
            self.failed([chat(payload, "stop")])
            trap.assert_not_called()
        self.assertNotIn(secret, output.getvalue())

    def test_10_cancel(self):
        for action in ("reset", "interrupt", "close"):
            s = self.session()
            events = []
            s.on_realtime_event(lambda e: events.append(e.type.name))

            def source():
                yield chat("x")
                getattr(s, action)()
                yield chat("late", "stop")

            self.send.return_value = Stream(source(), RuntimeError("cleanup"))
            r = s.ask_result("q")
            self.assertEqual(r.public_error_code, "session_closed" if action == "close"
                             else "request_cancelled")
            self.assertFalse(r.retryable)
            self.assertIsNone(r.text)
            self.assertEqual(events.count("SESSION_CLOSED" if action == "close"
                                          else "TURN_INTERRUPTED"), 1)
            self.assertNotIn("RESPONSE_DELTA", events)
            self.assertNotIn("TURN_COMPLETED", events)
            self.send.return_value.close.assert_called_once()

    def test_10_closed(self):
        s = self.session()
        s.close()
        self.assertEqual(s.ask_result("q").public_error_code, "session_closed")
        with self.assertRaises(facade.FacadeError):
            next(s.ask_stream("q"))
        self.assertFalse(self.requests)
        self.send.assert_not_called()

    def test_11_serial(self):
        s = self.session()
        self.send.side_effect = [[chat("x", "stop"), NS(choices=[], usage=NS(total_tokens=1))],
                                 [chat("lost"), TimeoutError()], [chat("y", "stop")]]
        results = [s.ask_result("q") for _ in range(3)]
        self.assertEqual([r.text for r in results], ["x", None, "y"])
        system = {"role": "system", "content": "system"}
        user = {"role": "user", "content": "q"}
        restored = [system, user, {"role": "assistant", "content": "x"}, user]
        self.assertEqual([call.kwargs["messages"] for call in self.send.call_args_list],
                         [[system, user], restored, restored])
        self.assertEqual([r.usage for r in results], [TextChatUsage(None, None, 1), None, None])
        self.assertEqual(len({r.turn_id for r in self.requests}), 3)
        self.assertEqual(len({r.generation_id for r in self.requests}), 3)

    def test_11_parallel(self):
        barrier = Barrier(2, timeout=5)

        def sender(**kw):
            text = kw["messages"][-1]["content"]
            yield chat(text)
            barrier.wait()
            yield NS(choices=[], usage=NS(total_tokens=int(text)))
            yield chat(reason="stop")

        self.send.side_effect = sender
        sessions = [self.session(), self.session()]
        with ThreadPoolExecutor(2) as pool:
            jobs = [pool.submit(s.ask_result, str(i)) for i, s in enumerate(sessions)]
            results = [job.result(timeout=8) for job in jobs]
        self.assertEqual([(r.text, r.usage.total_tokens) for r in results], [("0", 0), ("1", 1)])
        self.assertEqual(len({r.session_id for r in self.requests}), 2)

    def test_11_interrupt_while_waiting(self):
        entered, resume = Event(), Event()
        s = self.session()
        saved = []

        def sender():
            saved.append(self.requests[-1].active)
            yield chat("first")
            entered.set()
            if not resume.wait(5):
                raise TimeoutError()
            yield NS(choices=chat("late", "stop").choices, usage=NS(total_tokens=4))

        self.send.return_value = sender()
        with ThreadPoolExecutor(1) as pool:
            job = pool.submit(s.ask_result, "q")
            try:
                self.assertTrue(entered.wait(5))
                s.interrupt()
            finally:
                resume.set()
            r = job.result(timeout=8)
        self.assertTrue(r.is_interrupted)
        self.assertIsNone(r.usage)
        saved[0].consume(chat("later", "stop"))
        saved[0].body_part("after")
        self.assertEqual(self.requests[-1].result.body, "")
        self.assertFalse(saved[0].buffer._data)

    def test_11_release_reentry(self):
        def close():
            a = self.requests[-1].active
            a.consume(NS(choices=chat("late", "length").choices, usage=NS(total_tokens=5)))
            a.body_part("extra")
            a.chat_chunk(NS(usage=NS(total_tokens=7)), NS(finish_reason="length"), None)

        r = self.run_one([chat("x", "stop")], cleanup=close)
        self.assertEqual((r.text, r.usage), ("x", None))

    def denied(self, s):
        events = []
        s.on_realtime_event(events.append)
        count = len(self.requests)
        r = s.ask_result("q")
        self.assertEqual((r.outcome, r.finish_reason, r.public_error_code, r.retryable, r.text),
                         ("failed", "error", "unsupported_capability", False, None))
        for f in (lambda: s.ask("q"), lambda: next(s.ask_stream("q"))):
            with self.assertRaises(facade.FacadeError):
                f()
        self.assertEqual(len(self.requests), count)
        self.assertFalse(events)
        self.send.assert_not_called()

    def test_12_route(self):
        with self.assertRaises(facade.FacadeProviderError):
            self.session(None)
        self.create.assert_not_called()
        route = framework.create_text_chat_session()
        direct = self.session()
        for engine in (route._llm, direct._llm):
            self.denied(facade.TextChatSession(engine, route.info, settings=direct._settings))
        direct._llm = route._llm
        self.denied(direct)

    def test_12_legacy_engine(self):
        s = self.session()
        hook = Mock()
        s._llm = NS(ask_stream=hook, provider_name="openai", model_name=s.info.model,
                    _settings=s._settings, _open_raw_stream=hook)
        self.denied(s)
        hook.assert_not_called()

    def test_12_overrides(self):
        s = self.session()
        trap = Mock()
        for key in ("ask_stream", "_open_raw_stream"):
            with patch.object(s._llm, key, trap):
                self.denied(s)
            with patch.object(OpenAIEngine, key, trap):
                self.denied(s)
        trap.assert_not_called()

    def test_12_derived_and_missing(self):
        class Derived(OpenAIEngine):
            pass

        s = self.session()
        with patch.object(OpenAIEngine, "_open_raw_stream", None):
            self.denied(s)
        s._llm.__class__ = Derived
        self.denied(s)
        class DerivedSession(facade.TextChatSession):
            pass

        direct = self.session()
        self.denied(DerivedSession(direct._llm, direct.info, settings=direct._settings))

    def test_12_presend_cancel(self):
        for action in ("close", "reset", "interrupt"):
            s = self.session()
            s.on_realtime_event(lambda e: getattr(s, action)()
                                if e.type.name == "RESPONSE_STARTED" else None)
            self.assertFalse(s.ask_result("q").is_completed)
            self.assertEqual(self.requests[-1]._count, 0)
            self.send.assert_not_called()

    def test_13_character(self):
        s = framework.create_text_chat_session(provider="openai")
        self.send.return_value = [chat("[smile]x", "stop")]
        self.assertEqual(s.ask_result("q").text, "x")
        self.send.return_value = [NS(choices=[], usage=NS(total_tokens=8))]
        r = s.ask_result("q")
        self.assertFalse(r.is_completed)
        self.assertEqual(r.usage.total_tokens, 8)
        self.assertFalse(self.requests)

    def test_13_dispatch(self):
        s = self.session()
        trap = Mock()
        for key, entry in (("ask_stream", "ask"), ("ask", "ask_stream"), ("ask_result", "ask")):
            with patch.object(s, key, trap):
                with self.assertRaises(facade.FacadeError):
                    if entry == "ask":
                        s.ask("x")
                    else:
                        next(s.ask_stream("x"))
        with patch.object(facade.TextChatSession, "__getattribute__",
                          lambda obj, name: object.__getattribute__(obj, name)):
            self.denied(s)
        trap.assert_not_called()
        fake = NS(ask=lambda q: " legacy ")
        self.assertEqual(facade.TextChatSession.ask_result(fake, "q").text, "legacy")

    def test_13_public(self):
        self.assertEqual(tuple(framework.__all__), PUBLIC_API_NAMES)
        self.assertEqual(len(set(PUBLIC_API_NAMES)), 127)
        self.assertEqual(len(fields(facade.TextChatSessionInfo)), 18)
        self.assertEqual((FRAMEWORK_SOURCE_VERSION, TEXT_CHAT_API_VERSION), ("6.0.0", "4.0"))
        self.assertEqual([f.name for f in fields(TextChatResult)], [
            "outcome", "text", "public_error_code", "safe_message", "retryable",
            "public_metadata", "finish_reason", "usage"])
        r = TextChatResult("completed", "x", None, None, False, {})
        self.assertEqual(r, TextChatResult.completed("x", finish_reason="stop"))

    def test_13_import(self):
        subprocess.run([sys.executable, "-B", "-c", """
import sys
import framework
import framework._raw_text_buffer
for name in ('openai', 'google.genai', 'xai_sdk', 'config.secrets', 'dotenv'):
    assert name not in sys.modules, name
"""], check=True, timeout=15)

    def test_14_public_guard(self):
        self.cap.stop()
        with patch.object(factory, "_load_engine_class") as load:
            for p, model in (("openai", "gpt-6-luna"), ("xai", "grok-4.3"),
                             ("google", "gemini-3.1-flash-lite"),
                             ("google", "gemini-3.1-flash-lite-preview"), (None, None)):
                with self.assertRaises(facade.FacadeProviderError):
                    self.session(p, model=model)
            load.assert_not_called()
        self.send.assert_not_called()

    def test_14_direct(self):
        for p in PROVIDERS:
            s = self.session(p)
            with patch.object(factory, "_generation_capabilities", CAPABILITY):
                self.denied(facade.TextChatSession(s._llm, s.info, settings=s._settings))

    def test_14_mismatch(self):
        s = self.session()
        for kwargs in ({"provider": "xai", "model": "grok-4.3"}, {"route_name": "chat"},
                       {"model": "old"}, {"llm_mode": "default_route"}):
            self.denied(facade.TextChatSession(s._llm, replace(s.info, **kwargs),
                                               settings=s._settings))
        s._llm._settings = TextGenerationSettings(response_mode="raw")
        self.denied(s)

    def test_14_direct_capability(self):
        s = self.session()
        s._settings = s._llm._settings = TextGenerationSettings(
            max_output_tokens=128001, response_mode="raw")
        self.denied(s)
        s._settings = NS(response_mode="raw")
        self.denied(s)

    def test_14_unknown(self):
        with patch.object(factory, "_generation_capabilities",
                          return_value=factory.GenerationCapabilities(128000, True)):
            self.denied(self.session(model="old"))
        self.cap.stop()
        with self.assertRaises(facade.FacadeProviderError):
            self.session()
        self.send.assert_not_called()

    def test_r1_malformed_after_stop(self):
        for p, item in (
            ("openai", NS(choices=[NS(index=0, finish_reason=None)])),
            ("xai", NS(choices=[NS(index=0, finish_reason=None)])),
            ("google", NS(candidates=[], prompt_feedback=123)),
        ):
            with self.subTest(provider=p):
                self.failed(chunks(p, ["good"]) + [item], provider=p)
                self.assertEqual(self.requests[-1].result.provider_finish_reason, "stop")

    def test_r1_gemini_finish_evidence_before_body(self):
        for name, first in (("invalid text", NS(text=123)),
                            ("overflow", NS(text="a" * (L + 1)))):
            with self.subTest(case=name):
                item = gem(first, NS(function_call=NS(name="foo")), reason="STOP")
                self.failed([item], provider="google")
                attempt = self.requests[-1].result
                self.assertEqual((attempt.state, attempt.finish_reason), ("failed", "error"))
                self.assertEqual(attempt.provider_finish_reason, "unknown")
        with self.subTest(case="independent finish"):
            item = ReadOnce(prompt_feedback=RuntimeError("private"),
                            candidates=[NS(index=0, finish_reason="SAFETY")],
                            usage_metadata=NS(total_token_count=3))
            result = self.failed([item], provider="google")
            self.assertEqual(result.usage.total_tokens, 3)
            self.assertEqual(self.requests[-1].result.provider_finish_reason, "content_filter")

    def test_r1_candidate_uncertainty_blocks_retry(self):
        for p in PROVIDERS:
            for mode in ("invalid first index", "switch"):
                with self.subTest(provider=p, mode=mode):
                    invalid = mode == "invalid first index"
                    if p == "google":
                        data = ([gem(NS(text="foreign"), index=-1)] if invalid else
                                [gem(index=0), gem(NS(text="foreign"), index=1)])
                    else:
                        data = ([chat("foreign", index=-1)] if invalid else
                                [chat(index=0), chat("foreign", index=1)])
                    self.failed(data + [ConnectionError("private")],
                                code="provider_unavailable", provider=p)

    def test_r1_structure_boundaries(self):
        for p in PROVIDERS:
            if p == "google":
                valid = [NS(candidates=[]), NS(prompt_feedback=None), NS(prompt_feedback=NS()),
                         NS(prompt_feedback=NS(block_reason=None)),
                         NS(usage_metadata=NS(total_token_count=7))]
                malformed = [NS(candidates=[], prompt_feedback=x) for x in (123, {}, [], "bad")]
                self.failed([NS(prompt_feedback=NS(block_reason="SAFETY"))],
                            "content_filter", None, p, "blocked")
            else:
                valid = [NS(choices=[NS(delta=None)]), NS(choices=[]), chat(None), chat(""),
                         NS(choices=[], usage=NS(total_tokens=7))]
                malformed = [NS(choices=[NS(finish_reason=None)]),
                             NS(choices=[NS(delta=123, finish_reason="stop")])]
            with self.subTest(provider=p, case="legal tail"):
                result = self.run_one(chunks(p, ["good"]) + valid, p)
                self.assertEqual((result.text, result.usage.total_tokens), ("good", 7))
            for i, bad in enumerate(malformed):
                for after in (False, True):
                    for method in ("ask", "ask_result", "ask_stream"):
                        with self.subTest(provider=p, after=after, malformed=i, entry=method):
                            data = chunks(p, ["good"])
                            data.insert(len(data) if after else 1, bad)
                            if method == "ask_result":
                                self.failed(data, provider=p)
                            else:
                                with self.assertRaises(facade.FacadeError) as caught:
                                    self.run_one(data, p, method=method)
                                self.assertIsNone(caught.exception.__context__)
                                self.assertNotIn("private", str(caught.exception))
                            self.assertEqual([e.type.name for e in self.events],
                                             ["TURN_STARTED", "RESPONSE_STARTED", "TURN_FAILED"])
                            self.assertEqual(self.requests[-1].result.body, "")

    def test_r1_independent_metadata(self):
        for reason, expected in (("STOP", "unknown"), ("SAFETY", "content_filter")):
            for reverse in (False, True):
                with self.subTest(reason=reason, reverse=reverse):
                    normal = ReadOnce(text="good", thought=False, function_call=None)
                    tool = ReadOnce(function_call=NS(name="private", args={"private": "secret"}))
                    parts = [tool, normal] if reverse else [normal, tool]
                    self.failed([gem(*parts, reason=reason)], expected,
                                None if reason == "SAFETY" else "provider_request_failed",
                                "google", "blocked" if reason == "SAFETY" else "failed")
                    self.assertEqual(normal.reads, ["function_call", "thought", "text"])
                    self.assertEqual(tool.reads, ["function_call"])
                    self.assertNotIn("private", repr((self.events, self.legacy)))

        for failure in ("function_call", "thought", "finish_reason", "candidates"):
            with self.subTest(field=failure):
                faulty = ReadOnce(**{failure: RuntimeError("private")})
                tool = ReadOnce(function_call=NS(name="private"))
                if failure == "candidates":
                    chunk = faulty
                    chunk.values["prompt_feedback"] = NS(block_reason="SAFETY")
                elif failure == "finish_reason":
                    faulty.values["content"] = NS(parts=[tool])
                    chunk = NS(candidates=[faulty])
                else:
                    chunk = gem(faulty, tool, reason="STOP")
                chunk.usage_metadata = NS(total_token_count=0)
                result = self.failed([chunk, AssertionError("must not advance")],
                                     provider="google", cleanup=TimeoutError())
                self.assertEqual(result.usage.total_tokens, 0)
                self.assertEqual(faulty.reads.count(failure), 1)
                if failure != "candidates":
                    self.assertEqual(tool.reads, ["function_call"])
                self.assertEqual(self.requests[-1].result.provider_finish_reason,
                                 "content_filter" if failure == "candidates" else "unknown")
                self.assertIsInstance(next(self.stream.items), AssertionError)

        for first in (NS(text=123), NS(text="a" * (L + 1))):
            later = ReadOnce(text="forbidden")
            item = gem(first, later, NS(function_call=NS()), reason="STOP")
            self.failed([item, chat("late")], provider="google")
            self.assertFalse(later.reads)
            self.assertEqual(self.requests[-1].result.provider_finish_reason, "unknown")
            self.assertEqual(next(self.stream.items).choices[0].delta.content, "late")

    def test_r1_retry_boundaries(self):
        for p in PROVIDERS:
            google = p == "google"
            header = gem() if google else chat()
            tail = (NS(candidates=[], prompt_feedback=NS(), usage_metadata=NS(total_token_count=0))
                    if google else NS(choices=[], usage=NS(total_tokens=0)))
            other = (gem(NS(function_call=NS()), index=1, reason="SAFETY") if google else
                     chat("foreign", "content_filter", 1, refusal="private"))
            if google:
                header.candidates.extend(other.candidates)
            else:
                header.choices.extend(other.choices)
            for error, code in ((TimeoutError, "timeout"), (ConnectionError, "provider_unavailable")):
                for prefix in ([], [header, header], [tail]):
                    with self.subTest(provider=p, error=code, headers=len(prefix)):
                        r = self.run_one(prefix + [error()], p)
                        self.assertEqual((r.public_error_code, r.retryable), (code, True))
                for cleanup in (True, False):
                    with self.subTest(provider=p, error=code, cleanup=cleanup):
                        received = []

                        def release():
                            received.append(self.requests[-1].active.buffer.body_received)
                            if cleanup:
                                raise error()

                        data = [header, other, header, tail]
                        r = self.failed(data if cleanup else data + [error()], provider=p,
                                        code=code, cleanup=release)
                        self.assertEqual(received, [False])
                        self.assertEqual(r.usage.total_tokens, 0)
                        self.assertEqual(self.requests[-1].result.provider_finish_reason, "unknown")
            self.failed([header, other, header], "unknown", provider=p)
            blocked = gem(reason="SAFETY") if google else chat(reason="content_filter")
            self.failed([blocked, other], "content_filter", None, p, "blocked")
            self.assertTrue(self.run_one([ConnectionError()], p).retryable)
