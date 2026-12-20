"""Direct-only raw contract with real engines and local SDK doubles."""

import io
import logging
import socket
import sys
import unittest
from contextlib import ExitStack, contextmanager, redirect_stderr, redirect_stdout
from dataclasses import fields
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch

from framework import _text_generation_result as generation, facade
from framework.text_chat_result import TextChatUsage
from framework.text_generation_settings import TextGenerationSettings
from llm import factory
from llm.fallback_llm import FallbackLLM
from tests.test_gemini_raw_no_summary import Content, Part
from tests.test_raw_text_generation import BODY, Stream, chat, chunks
from tests.test_raw_text_history import ENTRIES, MODELS, SYSTEM, LocalSDK, enabled, tail


INPUT = "private-user-sentinel"
PARTIAL = "private-fragment-sentinel"
SECRET = "fake-key-sentinel"
ERROR = "private-sdk-sentinel"
CONFIG = facade._load_facade_config


class DirectOnlyTests(unittest.TestCase):
    def setUp(self):
        self.clients = []
        trap = Mock(side_effect=AssertionError("network"))
        self.addCleanup(trap.assert_not_called)
        for owner, name in ((socket, "getaddrinfo"), (socket, "create_connection"),
                            (socket.socket, "connect"), (socket.socket, "connect_ex"),
                            (socket.socket, "sendto")):
            self.enterContext(patch.object(owner, name, trap))
        genai = NS(Client=self.client, types=NS(Content=Content, Part=Part))
        self.enterContext(patch.dict(sys.modules, {
            "config.secrets": NS(OPENAI_API_KEY=SECRET, GOOGLE_API_KEY=SECRET, XAI_API_KEY=SECRET),
            "openai": NS(OpenAI=self.client), "google": NS(genai=genai), "google.genai": genai,
        }))
        config = NS(app_preset="text_chat", character_name="demo",
                    input_language_code="ja", output_language_code="en")
        self.enterContext(patch.object(facade, "_load_facade_config", return_value=config))
        self.enterContext(patch.object(facade, "_build_system_instruction", return_value=SYSTEM))

    def client(self, **kwargs):
        client = LocalSDK()
        self.clients.append(client)
        self.addCleanup(client.summary.assert_not_called)
        return client

    def reject(self, error=facade.FacadeProviderError,
               message="Unsupported text generation settings", **options):
        before = len(self.clients)
        with ExitStack() as stack:
            spies = {}
            for key, owner, name in (
                ("catalog", facade, "_resolve_catalog_llm"),
                ("load", factory, "_load_engine_class"),
                ("build", factory, "create_llm"),
                ("fallback", FallbackLLM, "__init__"),
                ("session", facade.TextChatSession, "__init__"),
                ("request", generation._RawRequest, "__init__"),
                ("event", facade.TextChatSession, "_emit_realtime_event"),
            ):
                spies[key] = stack.enter_context(patch.object(
                    owner, name, autospec=True, side_effect=getattr(owner, name)))
            caught = None
            try:
                facade.create_text_chat_session(**{"response_mode": "raw", **options})
            except facade.FacadeError as exc:
                caught = exc
            counts = {key: spy.call_count for key, spy in spies.items()}
            clients = self.clients[before:]
            counts.update(sdk=len(clients), chats=sum(len(c.created) for c in clients),
                          sends=sum(len(c.payloads) for c in self.clients))
            self.assertFalse(any(counts.values()), counts)
            self.assertIs(type(caught), error)
            if message is not None:
                self.assertEqual(str(caught), message)

    @patch.object(factory, "_generation_capabilities", enabled)
    def test_route_rejected_before_construction(self):
        for limit in ({}, {"max_output_tokens": 8192}):
            settings = TextGenerationSettings(response_mode="raw", **limit)
            for provider in ("google", "xai"):
                self.assertTrue(factory._generation_capabilities(provider, MODELS[provider]).raw)
                factory.validate_generation_settings(provider, MODELS[provider], settings=settings)
            for options in ({}, {"provider": None}, {"provider": ""},
                            {"model": MODELS["google"]}, {"provider": None, "model": MODELS["xai"]}):
                with self.subTest(limit=limit, options=options):
                    self.reject(**limit, **options)

    @patch.object(factory, "_generation_capabilities", enabled)
    def test_validation_order(self):
        for options in ({"max_output_tokens": v} for v in (False, True, 0, -1, "1")):
            self.reject(facade.FacadeConfigError, "Invalid text generation settings", **options)
        self.reject(facade.FacadeConfigError, "Invalid text generation settings", response_mode="RAW")
        with patch.object(facade, "_load_facade_config", CONFIG), \
                patch("config.loader.load_preset_file", side_effect=FileNotFoundError):
            self.reject(facade.FacadeConfigError,
                        "Facade preset not found: 'missing'. Pass an existing text-only preset name, "
                        "such as 'text_chat'.", preset="missing")
        for provider in ("  ", "unknown"):
            self.reject(message=None, provider=provider)
        for provider, model in MODELS.items():
            self.reject(provider=provider, model="unsupported")
            self.reject(provider=provider, model=model,
                        max_output_tokens=65537 if provider == "google" else 128001)

    def test_public_disabled(self):
        self.reject()
        for provider, model in [*MODELS.items(), ("google", "gemini-3.1-flash-lite-preview")]:
            self.assertFalse(factory._generation_capabilities(provider, model).raw)
            self.reject(provider=provider, model=model)

    def session(self, provider, **options):
        count = len(self.clients)
        with patch.object(factory, "create_llm", wraps=factory.create_llm) as build, \
                patch.object(factory, "_load_engine_class", wraps=factory._load_engine_class) as load:
            session = facade.create_text_chat_session(provider=provider, response_mode="raw", **options)
        build.assert_called_once()
        load.assert_called_once()
        self.assertEqual(len(self.clients), count + 1)
        self.assertIs(session._llm.client, self.clients[-1])
        self.assertEqual(len(self.clients[-1].created), int(session.info.provider == "google"))
        self.assertEqual(session._raw_history, ())
        return session

    @contextmanager
    def measure(self, session, sends, requests=1, *, cancelled_before=False):
        clients = list(self.clients)
        counts = [len(c.payloads) for c in clients]
        with ExitStack() as stack:
            def spy(cls, method):
                return stack.enter_context(patch.object(
                    cls, method, autospec=True, side_effect=getattr(cls, method)))

            request = spy(generation._RawRequest, "__init__")
            execute = spy(generation._RawRequest, "execute")
            attempt = spy(generation._RawAttempt, "__init__")
            yield
        attempts = 0 if cancelled_before else requests
        self.assertEqual((request.call_count, execute.call_count, attempt.call_count),
                         (requests, requests, attempts))
        if requests:
            obj = request.call_args.args[0]
            self.assertIs(execute.call_args.args[0], obj)
            if attempts:
                self.assertIs(attempt.call_args.args[1], obj)
            self.assertEqual(obj._count, attempts)
            self.assertIsNone(obj.active)
            self.assertTrue(obj._released)
        self.assertFalse(session._generation_requests)
        self.assertIsNone(session._active_realtime_turn_context)
        self.assertEqual(self.clients, clients)
        for client, before in zip(clients, counts):
            self.assertEqual(len(client.payloads) - before,
                             sends if client is getattr(session._llm, "client", None) else 0)

    def failed_call(self, session, method, *, sends=1, requests=1):
        events, legacy = [], []
        session.on_realtime_event(events.append)
        session.on_event(legacy.append)
        output = io.StringIO()
        logger = logging.getLogger()
        handler = logging.StreamHandler(output)
        logger.addHandler(handler)
        result = None
        try:
            with self.measure(session, sends, requests), redirect_stdout(output), redirect_stderr(output):
                if method == "ask_result":
                    result = session.ask_result(INPUT)
                    self.assertFalse(result.is_completed)
                    self.assertIsNone(result.text)
                    diagnostic = [getattr(result, field.name) for field in fields(result)]
                else:
                    with self.assertRaises(facade.FacadeProviderError) as caught:
                        value = getattr(session, method)(INPUT)
                        if method == "ask_stream":
                            next(value)
                    self.assertIsNone(caught.exception.__cause__)
                    self.assertIsNone(caught.exception.__context__)
                    diagnostic = str(caught.exception)
        finally:
            logger.removeHandler(handler)
        # The legacy start callback explicitly carries the user's own input.
        if requests:
            self.assertEqual([event.type for event in legacy], ["response_started", "error"])
            self.assertEqual(legacy[0].data, {"text": INPUT})
        for marker in (INPUT, PARTIAL, SECRET, ERROR):
            self.assertNotIn(marker, repr((diagnostic, events, legacy[1:], output.getvalue())))
        names = [event.type.name for event in events]
        if requests:
            self.assertEqual(names, ["TURN_STARTED", "RESPONSE_STARTED", "TURN_FAILED"])
        else:
            self.assertFalse(events or legacy)
        return result

    @patch.object(factory, "_generation_capabilities", enabled)
    def test_runtime_defense(self):
        route = facade.create_text_chat_session()
        direct = self.session("openai")
        for engine, info in ((route._llm, route.info), (direct._llm, route.info),
                             (route._llm, direct.info)):
            session = facade.TextChatSession(engine, info, settings=direct._settings)
            for method in ENTRIES:
                result = self.failed_call(session, method, sends=0, requests=0)
                if method == "ask_result":
                    self.assertEqual((result.outcome, result.finish_reason, result.public_error_code,
                                      result.retryable, result.usage),
                                     ("failed", "error", "unsupported_capability", False, None))

    def success(self, session, method="ask_result", text="next", limit=1000, explicit=False):
        provider = session.info.provider
        client = session._llm.client
        before = session._raw_history
        created = len(client.created)
        stream = Stream(chunks(provider, [BODY]) + [tail(provider, 7)])
        client.response = stream
        events = []
        session.on_realtime_event(lambda event: events.append(event.type.name))
        with self.measure(session, 1):
            output = getattr(session, method)(text)
            if method == "ask_result":
                self.assertEqual((output.outcome, output.text, output.finish_reason, output.usage),
                                 ("completed", BODY, "stop", TextChatUsage(None, None, 7)))
            elif method == "ask_stream":
                self.assertEqual(next(output), BODY)
                self.assertEqual(session._raw_history, before + ((text, BODY),))
                stream.close.assert_called_once_with()
                self.assertEqual(list(output), [])
            else:
                self.assertEqual(output, BODY)
        self.assertEqual(events, ["TURN_STARTED", "RESPONSE_STARTED", "RESPONSE_DELTA",
                                  "RESPONSE_COMPLETED", "TURN_COMPLETED"])
        stream.close.assert_called_once_with()
        self.assertEqual(session._raw_history, before + ((text, BODY),))
        records, options = client.payloads[-1]
        google = provider == "google"
        self.assertEqual(len(client.created) - created, int(google))
        expected = [] if google else [("system", SYSTEM)]
        for user, answer in before:
            expected.extend([("user", user), ("model" if google else "assistant", answer)])
        self.assertEqual(records, expected + [("user", text)])
        if google:
            self.assertEqual(options[0], MODELS[provider])
            self.assertEqual(options[1]["max_output_tokens"], limit)
        else:
            self.assertEqual(options["model"], MODELS[provider])
            self.assertEqual(options["max_completion_tokens"], limit)
            if provider == "xai" and explicit:
                self.assertNotIn("reasoning_effort", options)
            else:
                self.assertEqual(options["reasoning_effort"], "none")

    @patch.object(factory, "_generation_capabilities", enabled)
    def test_success(self):
        for provider, model in MODELS.items():
            alias = {"google": " GeMiNi ", "xai": " GROK "}.get(provider, " OpenAI ")
            for method in ENTRIES:
                for explicit in (False, True):
                    with self.subTest(provider=provider, method=method, explicit=explicit):
                        options = dict(model=model, max_output_tokens=8192) if explicit else {}
                        session = self.session(alias, **options)
                        self.assertEqual((session.info.provider, session.info.model), (provider, model))
                        self.success(session, method, limit=8192 if explicit else 1000,
                                     explicit=explicit)

    @patch.object(factory, "_generation_capabilities", enabled)
    def test_no_resend_or_switch(self):
        for provider in MODELS:
            for method in ENTRIES:
                for case in ("connect", "unknown_send", "read", "write", "space", "partial",
                             "after_stop", "cleanup"):
                    with self.subTest(provider=provider, method=method, case=case):
                        session = self.session(provider)
                        self.success(session, text="prior")
                        previous = session._raw_history
                        client = session._llm.client
                        pieces = chunks(provider, [" \n" if case == "space" else PARTIAL])
                        client.response = {
                            "connect": TimeoutError(ERROR),
                            "unknown_send": RuntimeError(ERROR),
                            "read": Stream([ConnectionError(ERROR)]),
                            "write": BrokenPipeError(ERROR),
                            "space": Stream(pieces[:-1] + [ConnectionError(ERROR)]),
                            "partial": Stream(pieces[:-1] + [TimeoutError(ERROR)]),
                            "after_stop": Stream(pieces + [TimeoutError(ERROR)]),
                            "cleanup": Stream(pieces, RuntimeError(ERROR)),
                        }[case]
                        result = self.failed_call(session, method)
                        if isinstance(client.response, Stream):
                            client.response.close.assert_called_once_with()
                        if method == "ask_result":
                            self.assertEqual((result.outcome, result.finish_reason), ("failed", "error"))
                            if case == "connect":
                                self.assertEqual(result.public_error_code, "timeout")
                            if case in ("connect", "read"):
                                self.assertTrue(result.retryable)
                            if case in ("space", "partial", "after_stop", "cleanup"):
                                self.assertFalse(result.retryable)
                        self.assertIs(session._raw_history, previous)
                        self.success(session)
            self.success(self.session(provider))

    @patch.object(factory, "_generation_capabilities", enabled)
    def test_non_success_evidence(self):
        for outcome, reason, items in (
            ("rejected", "refused", [chat(PARTIAL, "stop", refusal=ERROR)]),
            ("blocked", "content_filter", [chat(PARTIAL, "content_filter")]),
            ("failed", "length", [chat(PARTIAL, "length")]),
            ("failed", "unknown", [chat(PARTIAL, "other")]),
            ("failed", "unknown", [tail("openai", 0)]),
            ("failed", "unknown", [tail("openai", 8)]),
            ("failed", "stop", [chat(reason="stop")]),
        ):
            with self.subTest(reason=reason, usage=not items[0].choices):
                session = self.session("openai")
                session._llm.client.response = Stream(items)
                result = self.failed_call(session, "ask_result")
                self.assertEqual((result.outcome, result.finish_reason), (outcome, reason))
                self.assertFalse(session._raw_history)
                if not items[0].choices:
                    self.assertEqual(result.usage.total_tokens, items[0].usage.total_tokens)

    @patch.object(factory, "_generation_capabilities", enabled)
    def test_cancellation_and_restore(self):
        for provider in MODELS:
            for action in ("before", "interrupt", "reset", "close", "restore", "invalid"):
                with self.subTest(provider=provider, action=action):
                    session = self.session(provider)
                    self.success(session)
                    previous = session._raw_history
                    if action == "restore":
                        session._raw_history = (("prior", None),)
                    if action == "before":
                        session.on_realtime_event(lambda event: session.interrupt()
                                                  if event.type.name == "RESPONSE_STARTED" else None)
                    events = []
                    session.on_realtime_event(lambda event: events.append(event.type.name))

                    def source():
                        yield chunks(provider, [PARTIAL])[0]
                        getattr(session, action)()
                        yield chunks(provider, ["late"])[-1]

                    stream = Stream(source())
                    session._llm.client.response = stream
                    during = action in ("interrupt", "reset", "close")
                    with self.measure(session, int(during), int(action != "invalid"),
                                      cancelled_before=action == "before"):
                        result = session.ask_result(None if action == "invalid" else INPUT)
                    code = {"restore": "unsupported_capability", "close": "session_closed",
                            "invalid": "invalid_request"}.get(action, "request_cancelled")
                    self.assertEqual(result.public_error_code, code)
                    self.assertIsNone(result.text)
                    self.assertFalse({"RESPONSE_DELTA", "RESPONSE_COMPLETED", "TURN_COMPLETED"}
                                     .intersection(events))
                    if during:
                        stream.close.assert_called_once_with()
                    if action in ("reset", "close"):
                        self.assertEqual(session._raw_history, ())
                    elif action != "restore":
                        self.assertIs(session._raw_history, previous)

    def test_character_model_only(self):
        session = facade.create_text_chat_session(model="ignored", max_output_tokens=65536)
        self.assertEqual(session.info.route_name, "chat")
        self.assertIsInstance(session._llm, FallbackLLM)
        self.assertEqual(len(self.clients), 2)
        self.clients[0].response = Stream([NS(text="primary", candidates=[])])
        self.assertEqual(session.ask("hello"), "primary")
        self.assertEqual([len(c.payloads) for c in self.clients], [1, 0])
        self.assertEqual(self.clients[0].payloads[0][1][1]["max_output_tokens"], 65536)
