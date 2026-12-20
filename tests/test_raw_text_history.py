"""Raw history through the real facade, engines and local SDK doubles."""

import io
import logging
import socket
import subprocess
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import fields
from threading import Barrier, Event
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch

import framework
from config.calibration import LLM_TEMPERATURE
from framework import _raw_text_history, facade
from framework._text_generation_result import _RawRequest
from framework.public_api import PUBLIC_API_NAMES
from framework.text_chat_result import TextChatResult, TextChatUsage
from framework.version import FRAMEWORK_SOURCE_VERSION, TEXT_CHAT_API_VERSION
from llm import factory
from tests.test_gemini_raw_no_summary import Content, Part
from tests.test_raw_text_generation import Stream, chat, chunks


MODELS = {"openai": "gpt-6-luna", "google": "gemini-3.1-flash-lite", "xai": "grok-4.3"}
ENTRIES = ("ask_result", "ask", "ask_stream")
ORIGINAL = factory._generation_capabilities
MARKER = "private-history-sentinel"
SYSTEM = "test instruction"


def enabled(provider, model):
    capabilities = ORIGINAL(provider, model)
    if provider in MODELS and model == MODELS[provider]:
        return capabilities._replace(raw=True)
    return capabilities


def tail(provider, number):
    if provider == "google":
        return NS(candidates=[], usage_metadata=NS(total_token_count=number))
    return NS(choices=[], usage=NS(total_tokens=number))


class LocalSDK:
    def __init__(self):
        self.chat = NS(completions=NS(create=self.complete))
        self.chats = NS(create=self.create)
        self.created = []
        self.payloads = []
        self.containers = []
        self.summary = Mock(side_effect=AssertionError("summary"))
        self.response = None
        self.restore = lambda history: history
        self.reads = 0

    def create(self, *, model, config, history=None):
        def read(*, curated):
            self.reads += 1
            if curated is not True or history is None:
                raise AssertionError("unexpected history read")
            return self.restore(history)

        def send(text):
            previous = [(item.role, item.parts[0].text) for item in history or ()]
            return self.generate(previous + [("user", text)], history, (model, config.copy()))

        trial = NS(send_message_stream=send, send_message=self.summary, get_history=read)
        self.created.append(trial)
        return trial

    def complete(self, *, messages, **options):
        return self.generate([(item["role"], item["content"]) for item in messages],
                             messages, options)

    def generate(self, records, container, settings):
        self.payloads.append((records, settings))
        self.containers.append(container)
        if isinstance(self.response, Exception):
            raise self.response
        return self.response


class RawHistoryTests(unittest.TestCase):
    def setUp(self):
        self.clients = []
        trap = Mock(side_effect=AssertionError("network"))
        self.addCleanup(trap.assert_not_called)
        for obj, name in ((socket, "getaddrinfo"), (socket, "create_connection"),
                          (socket.socket, "connect"), (socket.socket, "connect_ex"),
                          (socket.socket, "sendto")):
            self.enterContext(patch.object(obj, name, trap))
        self.types = NS(Content=Content, Part=Part)
        genai = NS(Client=self.client, types=self.types)
        self.enterContext(patch.dict(sys.modules, {
            "config.secrets": NS(OPENAI_API_KEY="fake", GOOGLE_API_KEY="fake", XAI_API_KEY="fake"),
            "openai": NS(OpenAI=self.client), "google": NS(genai=genai), "google.genai": genai,
        }))
        config = NS(app_preset="text_chat", character_name="demo",
                    input_language_code="ja", output_language_code="en")
        self.enterContext(patch.object(facade, "_load_facade_config", return_value=config))
        self.enterContext(patch.object(facade, "_build_system_instruction", return_value=SYSTEM))
        self.enterContext(patch.object(factory, "_generation_capabilities", enabled))

    def client(self, **options):
        client = LocalSDK()
        self.clients.append(client)
        self.addCleanup(client.summary.assert_not_called)
        return client

    def session(self, provider="openai", limit=8192):
        session = framework.create_text_chat_session(
            provider=provider, response_mode="raw", max_output_tokens=limit)
        self.assertEqual(session._raw_history, ())
        if provider:
            client = session._llm.client
            client.provider = provider
            client.limit = limit
            client.expected = []
            self.assertEqual(len(client.created), int(provider == "google"))
        return session

    def payload(self, client, text, count):
        self.assertEqual(len(client.payloads), count)
        provider = client.provider
        google = provider == "google"
        records = [] if google else [("system", SYSTEM)]
        for user, answer in client.expected:
            records.extend([("user", user), ("model" if google else "assistant", answer)])
        records.append(("user", text))
        if google:
            settings = (MODELS[provider], dict(system_instruction=SYSTEM,
                        max_output_tokens=client.limit, temperature=LLM_TEMPERATURE))
        else:
            settings = dict(model=MODELS[provider], stream=True, reasoning_effort="none",
                            max_completion_tokens=client.limit)
            if provider == "xai":
                settings["temperature"] = LLM_TEMPERATURE
        self.assertEqual(client.payloads[-1], (records, settings))

    def success(self, session, text="next", answer="answer", method="ask_result",
                parts=None, number=None):
        client = session._llm.client
        count = len(client.payloads) + 1
        token = count if number is None else number
        created, reads = len(client.created), client.reads
        stream = Stream(chunks(client.provider, parts or [answer]) + [tail(client.provider, token)])
        client.response = stream
        result = getattr(session, method)(text)
        if method == "ask_result":
            self.assertEqual((result.outcome, result.finish_reason, result.text, result.usage),
                             ("completed", "stop", answer, TextChatUsage(None, None, token)))
        elif method == "ask_stream":
            self.assertEqual(next(result), answer)
            stream.close.assert_called_once_with()
            self.assertEqual(list(result), [])
        else:
            self.assertEqual(result, answer)
        stream.close.assert_called_once_with()
        self.payload(client, text, count)
        if client.provider == "google":
            self.assertEqual(len(client.created), created + 1)
            self.assertEqual(client.reads, reads + int(bool(client.expected)))
            self.assertIsNot(client.created[-1], session._llm.chat)
        client.expected.append((text, answer))
        self.assertEqual(session._raw_history, tuple(client.expected))

    def seeded(self, provider="openai"):
        session = self.session(provider)
        self.success(session, "prior", MARKER)
        return session

    def failure(self, session, response, cleanup=None):
        client = session._llm.client
        count = len(client.payloads) + 1
        previous = session._raw_history
        client.response = response if isinstance(response, Exception) else Stream(response, cleanup)
        result = session.ask_result("failed request")
        self.assertIsNone(result.text)
        self.assertFalse(result.is_completed)
        self.assertIs(session._raw_history, previous)
        self.payload(client, "failed request", count)
        if isinstance(client.response, Stream):
            client.response.close.assert_called_once_with()
        self.success(session)
        return result

    def denied(self, session, code, text="denied"):
        counts = [len(client.payloads) for client in self.clients]
        previous = session._raw_history
        events = []
        if not session.is_closed:
            session.on_realtime_event(lambda event: events.append(event.type.name))
        for method in ENTRIES:
            with self.subTest(method=method):
                if method == "ask_result":
                    result = session.ask_result(text)
                    self.assertEqual((result.outcome, result.finish_reason, result.public_error_code,
                                      result.retryable, result.text, result.usage),
                                     ("failed", "error", code, False, None, None))
                    self.assertNotIn(MARKER, repr(result))
                else:
                    with self.assertRaises(facade.FacadeError) as caught:
                        output = getattr(session, method)(text)
                        if method == "ask_stream":
                            next(output)
                    self.assertIsNone(caught.exception.__context__)
                    self.assertIsNone(caught.exception.__cause__)
                    self.assertNotIn(MARKER, str(caught.exception))
        self.assertIs(session._raw_history, previous)
        self.assertEqual([len(client.payloads) for client in self.clients], counts)
        self.assertIn(events, ([], ["TURN_STARTED", "RESPONSE_STARTED", "TURN_FAILED"] * 3))

    def test_initial_and_successive_payloads(self):
        for provider in MODELS:
            for method in ENTRIES:
                with self.subTest(provider=provider, method=method):
                    session = self.session(provider)
                    for turn in range(3):
                        self.success(session, f"user{turn}", f"reply{turn}", method)

    def test_mixed_entries_and_repeated_input(self):
        for provider in MODELS:
            with self.subTest(provider=provider):
                session = self.session(provider)
                for method in ENTRIES:
                    self.success(session, "same", "same", method)

    def test_exact_text_roundtrip(self):
        parts = [' \t[happy]日本😀\r', '\n{"key":"\\\\value"}\n', '"e\u0301"  ']
        for provider in MODELS:
            with self.subTest(provider=provider):
                session = self.session(provider)
                self.success(session, "".join(reversed(parts)), "".join(parts), parts=parts)
                for text in ("", " \t\n", "final"):
                    self.success(session, text)

    def test_twenty_one_turns(self):
        for provider in MODELS:
            session = self.session(provider)
            for turn in range(1, 22):
                with self.subTest(provider=provider, turn=turn):
                    self.success(session, str(turn), f"answer{turn}")
                    if turn in (10, 11, 12, 20, 21):
                        self.assertEqual(len(session._raw_history), turn)

    def test_fresh_provider_containers(self):
        for provider in MODELS:
            with self.subTest(provider=provider):
                session = self.seeded(provider)
                self.success(session)
                client = session._llm.client
                earlier = client.containers[-1]
                first = earlier[0]
                if provider == "google":
                    part = first.parts[0]
                    part.text = "changed"
                    first.role = "model"
                else:
                    first["content"] = "changed"
                earlier.clear()
                self.success(session, "third")
                later = client.containers[-1]
                self.assertIsNot(earlier, later)
                self.assertIsNot(first, later[0])
                if provider == "google":
                    self.assertIsNot(part, later[0].parts[0])
                    self.assertIsNot(first.parts, later[0].parts)

    def test_character_history_isolation(self):
        for provider in MODELS:
            with self.subTest(provider=provider):
                session = self.session(provider)
                engine = session._llm
                if provider == "google":
                    original = engine.chat
                    engine.turn_count, engine.current_mood = 10, "seed"
                else:
                    engine.history.append({"role": "user", "content": "seed"})
                    original = [item.copy() for item in engine.history]
                self.success(session)
                self.success(session)
                if provider == "google":
                    self.assertIs(engine.chat, original)
                    self.assertEqual((engine.turn_count, engine.current_mood), (10, "seed"))
                else:
                    self.assertEqual(engine.history, original)

    def test_success_failure_success(self):
        for provider in MODELS:
            with self.subTest(provider=provider):
                session = self.seeded(provider)
                result = self.failure(session, TimeoutError(MARKER))
                self.assertEqual((result.public_error_code, result.retryable), ("timeout", True))
                self.success(session, "last")

    def test_partial_failure_no_commit(self):
        for provider in MODELS:
            for value in ("partial", " \n"):
                with self.subTest(provider=provider, value=value):
                    partial = chunks(provider, [value])[:-1]
                    result = self.failure(self.seeded(provider),
                                          partial + [tail(provider, 0), TimeoutError()])
                    self.assertFalse(result.retryable)
                    self.assertEqual(result.usage, TextChatUsage(None, None, 0))

    def test_rejected_blocked_length_unknown(self):
        for items, outcome, reason in (
            ([chat("x", "stop", refusal="no")], "rejected", "refused"),
            ([chat("x", "content_filter")], "blocked", "content_filter"),
            ([chat("x", "length")], "failed", "length"),
            ([chat("x", "other")], "failed", "unknown"),
            ([chat(" ", "stop")], "failed", "stop"),
            ([chat("", "stop")], "failed", "stop"),
            ([chat("x", "stop"), chat(reason="length")], "failed", "unknown"),
            ([chat("x", "stop", tool_calls=[NS()])], "failed", "unknown"),
        ):
            with self.subTest(reason=reason, outcome=outcome):
                result = self.failure(self.seeded(), items)
                self.assertEqual((result.outcome, result.finish_reason), (outcome, reason))

    def test_error_after_terminal(self):
        for last in (TimeoutError(), NS(choices="bad"), chat("switched", index=1)):
            with self.subTest(last=type(last).__name__):
                result = self.failure(self.seeded(), [chat("body", "stop"), tail("openai", 4), last])
                self.assertEqual(result.usage.total_tokens, 4)
                self.assertFalse(result.retryable)

    def test_release_failure_no_commit(self):
        for error in ([], [TimeoutError()]):
            with self.subTest(prior=bool(error)):
                result = self.failure(self.seeded(), [chat("body", "stop")] + error,
                                      RuntimeError(MARKER))
                self.assertEqual(result.finish_reason, "error")
                self.assertFalse(result.retryable)

    def test_raw_body_limits_and_encoding(self):
        limit = 16 * 1024 * 1024
        body = "a" * (limit - 3) + "日"
        session = self.seeded()
        self.success(session, "boundary", body)
        self.success(session)
        for value in (body + "x", "\ud800", 1):
            with self.subTest(kind=type(value).__name__, size=len(value) if type(value) is str else 0):
                result = self.failure(self.seeded(), [chat(value, "stop")])
                self.assertEqual((result.public_error_code, result.retryable),
                                 ("provider_request_failed", False))

    def test_corrupt_history_rejected(self):
        for provider in MODELS:
            session = self.seeded(provider)
            good = session._raw_history
            for bad in (None, list(good), ["u", "a"], ("u",), ("u", "a", "x"),
                        (1, "a"), ("u", 1), ("u", ""), ("u", " \n"), ("\ud800", "a"),
                        ("u", "\udfff")):
                with self.subTest(provider=provider, bad=type(bad).__name__):
                    session._raw_history = bad if bad is None or bad == list(good) else good + (bad,)
                    self.denied(session, "unsupported_capability")
            session._raw_history = good
            self.success(session)

    def test_invalid_raw_input(self):
        for provider in MODELS:
            session = self.seeded(provider)
            for value in (None, 7, b"bytes", "\ud800"):
                with self.subTest(provider=provider, kind=type(value).__name__):
                    self.denied(session, "invalid_request", value)
            self.success(session)

    def test_gemini_restore_failure(self):
        session = self.seeded("google")
        client = session._llm.client
        for owner, name in ((self.types, "Part"), (self.types, "Content"), (client.chats, "create")):
            with self.subTest(name=name), patch.object(owner, name, side_effect=TimeoutError(MARKER)):
                self.denied(session, "unsupported_capability")

        def change(history):
            history[0].parts[0].text = "changed"
            return history

        def extra(history):
            history[1].parts.append(Part(text="extra"))
            return history

        def tool(history):
            history[0].parts[0].function_call = NS()
            return history

        for restore in (Mock(side_effect=RuntimeError(MARKER)), lambda items: items[:-1],
                        lambda items: items + items, lambda items: items[::-1],
                        lambda items: tuple(items), change, extra, tool):
            with self.subTest(restore=type(restore).__name__), patch.object(client, "restore", restore):
                self.denied(session, "unsupported_capability")
        self.success(session)

    def test_materialization_failure_no_send(self):
        for provider in ("openai", "xai"):
            with self.subTest(provider=provider):
                session = self.seeded(provider)
                with patch.object(_raw_text_history, "_messages", side_effect=TimeoutError(MARKER)):
                    self.denied(session, "unsupported_capability")
                for invalid in (None, 1, "\ud800"):
                    with patch.object(session._llm, "base_instruction", invalid):
                        self.denied(session, "unsupported_capability")
                result = self.failure(session, TimeoutError())
                self.assertEqual(result.public_error_code, "timeout")

    def test_reset_clears_history(self):
        for provider in MODELS:
            with self.subTest(provider=provider):
                session = self.seeded(provider)
                self.success(session)
                client = session._llm.client
                settings = session._settings
                session.reset()
                client.expected.clear()
                self.assertEqual(len(client.payloads), 2)
                self.assertIs(session._settings, settings)
                self.assertEqual(session._raw_history, ())
                self.success(session)

    def test_reset_recovers_corrupt_history(self):
        session = self.seeded("google")
        session._raw_history = (("bad", None),)
        self.denied(session, "unsupported_capability")
        session.reset()
        session._llm.client.expected.clear()
        self.success(session)

    def test_interrupt_preserves_prior_pairs(self):
        session = self.seeded()
        client = session._llm.client

        def interrupted():
            yield chat("discard")
            session.interrupt()
            yield chat("late", "stop")

        client.response = interrupted()
        self.assertTrue(session.ask_result("cancel").is_interrupted)
        self.payload(client, "cancel", 2)
        self.success(session)

    def race(self, action):
        session = self.seeded()
        client = session._llm.client
        stream = Stream([chat("new", "stop"), tail("openai", 8)])
        client.response = stream
        execute = _RawRequest.execute
        ready, resume = Event(), Event()
        observations = []

        def pause(request, *args, **kwargs):
            done = execute(request, *args, **kwargs)
            observations.append((done.attempt.finish_reason, done.attempt.body, request._released))
            ready.set()
            if not resume.wait(8):
                raise TimeoutError
            return done

        with patch.object(_RawRequest, "execute", pause), ThreadPoolExecutor(1) as pool:
            job = pool.submit(session.ask_result, "pending")
            try:
                self.assertTrue(ready.wait(8))
                stream.close.assert_called_once_with()
                self.assertEqual(observations, [("stop", "new", True)])
                self.assertEqual(session._raw_history, tuple(client.expected))
                getattr(session, action)()
            finally:
                resume.set()
            result = job.result(timeout=10)
        self.payload(client, "pending", 2)
        self.assertIsNone(result.text)
        self.assertEqual(result.usage.total_tokens, 8)
        if action != "interrupt":
            client.expected.clear()
        self.assertEqual(session._raw_history, tuple(client.expected))
        if action == "close":
            self.assertEqual((result.public_error_code, result.finish_reason), ("session_closed", "error"))
            self.denied(session, "session_closed")
        else:
            self.assertEqual((result.outcome, result.public_error_code),
                             ("interrupted", "request_cancelled"))
            self.success(session)

    def test_reset_before_final_commit(self):
        self.race("reset")

    def test_interrupt_before_final_commit(self):
        self.race("interrupt")

    def test_close_before_final_commit(self):
        self.race("close")

    def test_independent_sessions_parallel(self):
        sessions = self.session(limit=8192), self.session(limit=16384)
        sessions[0].reset()
        barrier = Barrier(2, timeout=8)

        def run(session, index):
            client = session._llm.client

            def items():
                barrier.wait()
                yield chat(f"reply{index}", "stop")
                yield tail("openai", index)

            client.response = items()
            result = session.ask_result(f"input{index}")
            return result.text, result.usage.total_tokens

        with ThreadPoolExecutor(2) as pool:
            jobs = [pool.submit(run, session, index) for index, session in enumerate(sessions)]
            for index, job in enumerate(jobs):
                self.assertEqual(job.result(timeout=10), (f"reply{index}", index))
        for index, session in enumerate(sessions):
            client = session._llm.client
            self.payload(client, f"input{index}", 1)
            client.expected.append((f"input{index}", f"reply{index}"))
            self.assertEqual(session._raw_epoch, 1 - index)
            self.success(session)

    def test_duplicate_request_and_late_observation(self):
        session = self.seeded()
        client = session._llm.client
        ready, resume = Event(), Event()
        attempts = []

        def stream():
            attempts.append(next(iter(session._generation_requests)).active)
            ready.set()
            if not resume.wait(8):
                raise TimeoutError
            yield chat("accepted", "stop")

        client.response = stream()
        with ThreadPoolExecutor(1) as pool:
            job = pool.submit(session.ask_result, "first")
            try:
                self.assertTrue(ready.wait(8))
                self.assertEqual(session.ask_result("second").public_error_code, "invalid_request")
            finally:
                resume.set()
            self.assertEqual(job.result(timeout=10).text, "accepted")
        self.payload(client, "first", 2)
        client.expected.append(("first", "accepted"))
        attempts[0].consume(chat("late", "stop"))
        self.assertEqual(session._raw_history, tuple(client.expected))
        self.success(session)

    def test_commit_before_publish_and_first_yield(self):
        session = self.seeded()
        client = session._llm.client
        observed = []
        before = tuple(client.expected)
        after = before + (("publish", "published"),)

        def notify(event):
            observed.append((event.type.name, session._raw_history))
            if event.type.name == "RESPONSE_DELTA":
                session.interrupt()

        session.on_realtime_event(notify)
        client.response = Stream([chat("published", "stop")],
                                 lambda: observed.append(("close", session._raw_history)))
        output = session.ask_stream("publish")
        self.assertEqual(next(output), "published")
        self.payload(client, "publish", 2)
        self.assertEqual(session._raw_history, after)
        self.assertEqual([item for item in observed if item[0] in (
            "TURN_STARTED", "RESPONSE_STARTED", "close", "RESPONSE_DELTA",
            "RESPONSE_COMPLETED", "TURN_COMPLETED")], [
                ("TURN_STARTED", before), ("RESPONSE_STARTED", before), ("close", before),
                ("RESPONSE_DELTA", after), ("RESPONSE_COMPLETED", after), ("TURN_COMPLETED", after)])
        self.assertEqual(list(output), [])
        self.assertEqual(session._raw_history, after)

    def test_disabled_routes_and_information_boundary(self):
        with patch.object(factory, "_generation_capabilities", ORIGINAL):
            for provider in (*MODELS, None):
                with self.assertRaises(facade.FacadeProviderError):
                    self.session(provider)
            self.assertFalse(self.clients)
        with self.assertRaises(facade.FacadeProviderError):
            self.session(None)
        self.assertFalse(self.clients)
        route = framework.create_text_chat_session()
        direct = self.session()
        for engine in (route._llm, direct._llm):
            invalid = facade.TextChatSession(engine, route.info, settings=direct._settings)
            self.denied(invalid, "unsupported_capability")
        direct._llm = route._llm
        self.denied(direct, "unsupported_capability")
        self.assertFalse(any(client.payloads for client in self.clients))
        session = self.seeded()
        events = []
        session.on_realtime_event(events.append)
        diagnostics = io.StringIO()
        handler = logging.StreamHandler(diagnostics)
        logging.getLogger().addHandler(handler)
        try:
            with redirect_stdout(diagnostics), redirect_stderr(diagnostics):
                with patch.object(_raw_text_history, "_messages", side_effect=ValueError(MARKER)):
                    self.denied(session, "unsupported_capability")
        finally:
            logging.getLogger().removeHandler(handler)
        self.assertNotIn(MARKER, diagnostics.getvalue() + repr(events) + repr(session))
        self.success(session)
        self.assertEqual(tuple(framework.__all__), PUBLIC_API_NAMES)
        self.assertEqual(len(set(PUBLIC_API_NAMES)), 127)
        self.assertEqual(len(fields(TextChatResult)), 8)
        self.assertEqual(len(fields(facade.TextChatSessionInfo)), 18)
        self.assertEqual((FRAMEWORK_SOURCE_VERSION, TEXT_CHAT_API_VERSION), ("6.0.0", "4.0"))
        subprocess.run([sys.executable, "-B", "-c",
                        "import framework, sys; assert not set(('openai','google.genai',"
                        "'config.secrets','dotenv')).intersection(sys.modules)"], check=True, timeout=15)
