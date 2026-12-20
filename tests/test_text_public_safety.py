"""Offline public text diagnostics. Only actual display fields may carry content."""

import errno
import importlib
import io
import itertools
import json
import logging
import sys
import traceback
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch

from framework import facade
from llm import factory, fallback_llm
from tests import test_raw_direct_only as direct
from tests.test_raw_text_generation import Stream, chat, chunks
from tests.test_raw_text_history import ENTRIES, MODELS, enabled, tail


MARKS = {k: "synthetic-" + k + "-6c" for k in (
    "input", "partial", "credential", "header", "url", "path", "sdk", "primary", "secondary",
)}
INPUT = MARKS["input"]
PART = MARKS["partial"]
DETAIL = " ".join((INPUT, PART, MARKS["credential"], "Authorization: " + MARKS["header"],
                   "https://example.invalid/" + MARKS["url"], "C:\\local\\" + MARKS["path"],
                   MARKS["sdk"]))
DEBUG = tuple(itertools.product((False, True), repeat=2))
ERROR_KEYS = {"public_error_code", "safe_message", "retryable", "public_metadata"}


def leaks(value):
    return sorted(k for k, marker in MARKS.items() if marker in value)


def inspect_error(error):
    """Only called on ordinary exceptions, never on the hostile external exception."""
    pending, seen, findings = [error], set(), {}
    while pending:
        exc = pending.pop()
        if exc is None or id(exc) in seen:
            continue
        seen.add(id(exc))
        for key, value in (
            ("args", repr(exc.args)), ("display", str(exc)), ("attributes", repr(vars(exc))),
            ("trace", "".join(traceback.format_exception(exc))),
        ):
            found = leaks(value)
            if found:
                findings[f"{len(seen)}.{key}"] = found
        pending.extend((exc.__cause__, exc.__context__))
    return findings


def capture(call):
    try:
        call()
    except Exception as exc:
        return exc
    raise AssertionError("expected a public exception")


class Trap(Exception):
    calls = 0

    def __str__(self):
        self.calls += 1
        raise ValueError("unsafe string conversion")

    __repr__ = __str__


class SafetyTests(unittest.TestCase):
    def setUp(self):
        self.fx = direct.DirectOnlyTests()
        self.addCleanup(self.fx.doCleanups)
        self.fx.setUp()
        self.output = io.StringIO()
        self.enterContext(redirect_stdout(self.output))
        self.enterContext(redirect_stderr(self.output))
        self.logs = []
        handler = logging.Handler()
        handler.emit = self.logs.append
        root = logging.getLogger()
        root.addHandler(handler)
        self.addCleanup(root.removeHandler, handler)
        self.enterContext(patch.object(root, "level", logging.DEBUG))

    def diagnostics(self):
        found = set(leaks(self.output.getvalue()))
        for record in self.logs:
            found.update(leaks(record.getMessage() + repr((record.args, record.msg))))
            if record.exc_info:
                found.update(leaks("".join(traceback.format_exception(*record.exc_info))))
        self.output.seek(0)
        self.output.truncate()
        self.logs.clear()
        return sorted(found)

    def tearDown(self):
        self.assertFalse(self.diagnostics())

    def listen(self, session):
        self.events, self.legacy = [], []
        session.on_realtime_event(self.events.append)
        session.on_event(self.legacy.append)

    def check_events(self):
        for event in self.events:
            self.assertFalse(leaks(repr((event.safe_message, dict(event.public_metadata)))))
            if event.type.name not in ("RESPONSE_DELTA", "RESPONSE_COMPLETED"):
                self.assertFalse(leaks(repr(event.payload)))
        for event in self.legacy:
            allowed = {"response_started": "text", "response_chunk": "chunk"}.get(event.type)
            self.assertFalse(leaks(repr({k: v for k, v in event.data.items() if k != allowed})))
            if event.type == "error":
                self.assertEqual(set(event.data), ERROR_KEYS)

    def test_default_debug_matrix(self):
        for flags, case in itertools.product(DEBUG, ("success", "failover", "partial", "both", "close")):
            with self.subTest(flags=flags, case=case), patch.multiple(
                    fallback_llm, DEBUG=flags[0], DEBUG_FALLBACK=flags[1]):
                s = facade.create_text_chat_session()
                self.listen(s)
                primary, secondary = self.fx.clients[-2:]
                front = NS(text=PART)
                first = RuntimeError(MARKS["primary"] + DETAIL)
                primary.response = Stream({
                    "success": [front], "close": [front, first], "partial": [front, first],
                }.get(case, [first]))
                secondary.response = Stream([RuntimeError(MARKS["secondary"] + DETAIL)]
                                            if case == "both" else [chat("next", "stop")])
                if case == "close":
                    stream = s.ask_stream(INPUT)
                    self.assertEqual(next(stream), PART)
                    stream.close()
                else:
                    result = s.ask_result(INPUT)
                    self.assertEqual(result.text, {"success": PART, "partial": PART + "next",
                                                   "both": None}.get(case, "next"))
                    self.assertFalse(leaks(repr((result.safe_message, result.public_metadata))))
                self.assertEqual((len(primary.payloads), len(secondary.payloads)),
                                 (1, int(case not in ("success", "close"))))
                self.check_events()
                self.assertFalse(self.diagnostics())

    def test_standalone_debug_matrix(self):
        for flags, case in itertools.product(DEBUG, ("success", "trap", "partial", "both", "close")):
            with self.subTest(flags=flags, case=case), patch.multiple(
                    fallback_llm, DEBUG=flags[0], DEBUG_FALLBACK=flags[1]):
                first, last = Trap(), RuntimeError(MARKS["secondary"])
                closed = []

                def primary(text):
                    try:
                        if case in ("partial", "success", "close"):
                            yield PART, []
                        if case != "success":
                            raise first
                    finally:
                        closed.append(True)
                        if case == "close":
                            raise RuntimeError(DETAIL)

                a = NS(ask_stream=Mock(side_effect=primary), provider_name=MARKS["primary"])
                b = NS(ask_stream=Mock(return_value=iter([("ok", [])])), provider_name="next")
                if case == "both":
                    b.ask_stream.side_effect = last
                stream = fallback_llm.FallbackLLM(a, b).ask_stream(INPUT)
                if case == "close":
                    self.assertEqual(next(stream)[0], PART)
                    stream.close()
                elif case == "both":
                    exc = capture(lambda: list(stream))
                    self.assertTrue(exc is last)
                    self.assertTrue(last.__context__ is None)
                else:
                    got = []
                    try:
                        got.extend(t for t, _ in stream)
                    except ValueError:
                        pass
                    self.assertEqual((first.calls, b.ask_stream.call_count, len(got)),
                                     (0, int(case != "success"), 2 if case == "partial" else 1))
                self.assertEqual((len(closed), a.ask_stream.call_count, b.ask_stream.call_count,
                                  first.calls), (1, 1, int(case not in ("success", "close")), 0))
                self.assertFalse(self.diagnostics())

    def test_external_debug_failover(self):
        info = facade.create_text_chat_session().info
        for flags in DEBUG:
            with self.subTest(flags=flags), patch.multiple(
                    fallback_llm, DEBUG=flags[0], DEBUG_FALLBACK=flags[1]):
                error = Trap()
                a = NS(ask_stream=Mock(side_effect=error), provider_name=MARKS["primary"])
                b = NS(ask_stream=Mock(return_value=iter([("ok", [])])), provider_name="next")
                s = facade.TextChatSession(fallback_llm.FallbackLLM(a, b), info)
                self.listen(s)
                result = s.ask_result(INPUT)
                detected = self.diagnostics()
                self.assertEqual((a.ask_stream.call_count, b.ask_stream.call_count, error.calls,
                                  result.text, result.public_error_code, detected),
                                 (1, 1, 0, "ok", None, []))
                self.check_events()

    def test_standard_character_failures(self):
        for provider, legacy, entry in itertools.product(MODELS, (False, True), ENTRIES):
            with self.subTest(provider=provider, legacy=legacy, entry=entry):
                s = facade.create_text_chat_session(provider=provider,
                                                    model="old-model" if legacy else None)
                self.listen(s)
                sdk = self.fx.clients[-1]
                sdk.response = Stream([RuntimeError(DETAIL)])
                if entry == "ask_result":
                    result = s.ask_result(INPUT)
                    self.assertEqual(result.public_error_code, "provider_request_failed")
                    self.assertFalse(leaks(repr(result)))
                else:
                    exc = capture(lambda: list(getattr(s, entry)(INPUT)))
                    self.assertIs(type(exc), RuntimeError)
                    self.assertFalse(inspect_error(exc))
                    self.assertIsNone(exc.__cause__)
                    self.assertIsNone(exc.__context__)
                    self.assertEqual(str(exc), provider + " failed: text generation failed")
                self.assertEqual(len(sdk.payloads), 1)
                self.assertEqual([e.type.name for e in self.events],
                                 ["TURN_STARTED", "RESPONSE_STARTED", "TURN_FAILED"])
                self.check_events()

    def test_final_exception_isolation(self):
        s = facade.create_text_chat_session()
        self.listen(s)
        for client, key in zip(self.fx.clients, ("primary", "secondary")):
            client.response = RuntimeError(MARKS[key])
        exc = capture(lambda: s.ask(INPUT))
        self.assertEqual([len(c.payloads) for c in self.fx.clients], [1, 1])
        self.assertEqual([e.type for e in self.legacy], ["response_started", "error"])
        self.check_events()
        self.assertFalse(inspect_error(exc))
        self.assertIsNone(exc.__context__)

    def test_external_character_identity(self):
        for entry in ENTRIES:
            with self.subTest(entry=entry):
                error = RuntimeError(DETAIL)

                def stream(text):
                    yield PART, []
                    raise error

                s = facade.TextChatSession(NS(ask_stream=stream), facade.create_text_chat_session(provider="openai").info)
                self.listen(s)
                states = []
                s.on_state_change(lambda e: states.append(e.new_state))
                if entry == "ask_result":
                    result = s.ask_result(INPUT)
                    self.assertFalse(leaks(repr(result)))
                    self.assertIsNone(result.text)
                else:
                    exc = capture(lambda: list(getattr(s, entry)(INPUT)))
                    self.assertIs(exc, error)
                self.assertEqual(states, ["responding", "error", "idle"])
                self.assertEqual(self.legacy[1].data["chunk"], PART)
                self.assertEqual([e.type for e in self.legacy],
                                 ["response_started", "response_chunk", "error"])
                self.check_events()

    def test_provider_and_validation(self):
        for options in (dict(provider=DETAIL), dict(provider=DETAIL, response_mode="raw"),
                        dict(provider="openai", model=DETAIL, max_output_tokens=1),
                        dict(provider="google", max_output_tokens=65537),
                        dict(provider="xai", response_mode="raw"),
                        dict(max_output_tokens=DETAIL), dict(response_mode=DETAIL)):
            with self.subTest(keys=tuple(options)):
                exc = capture(lambda: facade.create_text_chat_session(**options))
                expected = facade.FacadeProviderError if "provider" in options else facade.FacadeConfigError
                self.assertIs(type(exc), expected)
                self.assertFalse(self.fx.clients)
                self.assertFalse(inspect_error(exc))
                self.assertIsNone(exc.__context__)

    def test_config_inputs(self):
        for case in ("preset", "character", "feature"):
            with self.subTest(case=case), patch.object(facade, "_load_facade_config", direct.CONFIG), \
                    patch("config.loader.load_preset_file") as preset, \
                    patch("config.loader.load_character_data") as character:
                preset.return_value = {"tts_provider": DETAIL}
                character.return_value = NS(profile={}, system_prompt="", vts_hotkeys={})
                if case == "preset":
                    preset.side_effect = FileNotFoundError(DETAIL)
                if case == "character":
                    character.side_effect = ValueError(DETAIL)
                exc = capture(lambda: facade.create_text_chat_session(preset=DETAIL, character_name=DETAIL))
                self.assertIs(type(exc), facade.FacadeConfigError)
                self.assertEqual((preset.call_count, character.call_count), (1, int(case != "preset")))
                self.assertFalse(self.fx.clients)
                self.assertFalse(inspect_error(exc))
                self.assertIsNone(exc.__context__)

    def test_extended_factory(self):
        for error in (RuntimeError, ValueError, PermissionError):
            with self.subTest(error=error), patch.object(factory, "create_llm",
                                                         side_effect=error(DETAIL)) as create:
                exc = capture(lambda: facade.create_text_chat_session(
                    provider="openai", max_output_tokens=10))
                self.assertIs(type(exc), facade.FacadeProviderError)
                create.assert_called_once()
                self.assertFalse(self.fx.clients)
                self.assertFalse(inspect_error(exc))
                self.assertIsNone(exc.__context__)

    def test_sdk_initialization(self):
        for provider, extended, error in itertools.product(
                MODELS, (False, True, None), (ValueError, TypeError, RuntimeError, OSError, ImportError)):
            with self.subTest(provider=provider, extended=extended, error=error):
                target, attr = ((sys.modules["google"].genai, "Client") if provider == "google"
                                else (sys.modules["openai"], "OpenAI"))
                with patch.object(target, attr, side_effect=error(DETAIL)) as client:
                    exc = capture(lambda: facade.create_text_chat_session(
                        provider=provider, model="old-model" if extended is None else None,
                        max_output_tokens=10 if extended else None))
                expected = facade.FacadeProviderError if extended or error is ValueError else error
                self.assertIs(type(exc), expected)
                client.assert_called_once()
                self.assertFalse(self.fx.clients)
                self.assertFalse(inspect_error(exc))
                self.assertIsNone(exc.__context__)

    def test_google_recreation(self):
        for case in ("initial", "reset", "summary"):
            with self.subTest(case=case):
                sdk = direct.LocalSDK()
                sdk.summary.side_effect = None
                sdk.summary.return_value = NS(text="Normal")
                with patch.object(sys.modules["google"].genai, "Client", return_value=sdk):
                    create = lambda: facade.create_text_chat_session(provider="google")
                    if case != "initial":
                        s = create()
                        s._llm.turn_count = 10
                    with patch.object(sdk.chats, "create", side_effect=RuntimeError(DETAIL)) as build:
                        action = {"initial": create, "reset": lambda: s.reset(),
                                  "summary": lambda: s.ask(INPUT)}[case]
                        exc = capture(action)
                    build.assert_called_once()
                    self.assertEqual(sdk.summary.call_count, int(case == "summary"))
                    self.assertFalse(sdk.payloads)
                    self.assertIs(type(exc), RuntimeError)
                    self.assertFalse(inspect_error(exc))
                    self.assertIsNone(exc.__context__)

    def raw(self, entry, items, *, provider="openai", code=None, reason="stop",
            outcome="failed", realtime="PROVIDER_ERROR", retry=False, cleanup=None,
            restore=False, answer=None):
        with patch.object(factory, "_generation_capabilities", enabled):
            s = self.fx.session(provider)
            self.listen(s)
            sdk = s._llm.client
            stream = Stream(items, cleanup)
            sdk.response = stream
            if restore:
                s._raw_history = (("corrupt",),)
            before = s._raw_history
            output = []
            if entry == "ask_result":
                r = s.ask_result(INPUT)
                self.assertEqual((r.outcome, r.finish_reason, r.public_error_code, r.retryable),
                                 (outcome, reason, code, retry))
                self.assertFalse(leaks(repr((r.safe_message, r.public_metadata))))
                if answer is None:
                    self.assertIsNone(r.text)
                else:
                    output.append(r.text)
                    self.assertEqual(r.usage.total_tokens, 8)
            elif answer is None:
                def invoke():
                    if entry == "ask":
                        output.append(s.ask(INPUT))
                    else:
                        output.extend(s.ask_stream(INPUT))
                exc = capture(invoke)
                self.assertIsInstance(exc, facade.FacadeError)
                self.assertFalse(inspect_error(exc))
                self.assertIsNone(exc.__context__)
                self.assertIsNone(exc.__cause__)
            elif entry == "ask":
                output.append(s.ask(INPUT))
            else:
                it = s.ask_stream(INPUT)
                self.assertEqual(len(sdk.payloads), 0)
                output.append(next(it))
                self.assertFalse(s._generation_requests)
                self.assertIsNone(s._raw_owner)
                stream.close.assert_called_once()
                self.assertEqual(self.events[-1].type.name, "TURN_COMPLETED")
                self.assertEqual(list(it), [])
            self.assertEqual(len(sdk.payloads), int(not restore))
            self.assertEqual(stream.close.call_count, int(not restore))
            self.assertEqual(self.legacy[0].data["text"], INPUT)
            expected = ["TURN_STARTED", "RESPONSE_STARTED"]
            if answer is not None:
                self.assertEqual(output, [answer])
                expected.extend(["RESPONSE_DELTA", "RESPONSE_COMPLETED", "TURN_COMPLETED"])
                self.assertEqual([e.type for e in self.legacy],
                                 ["response_started", "response_chunk", "response_completed"])
                self.assertEqual(self.legacy[1].data["chunk"], answer)
                self.assertEqual([e.payload.text for e in self.events[2:4]], [answer, answer])
            else:
                expected.append("TURN_FAILED")
                self.assertFalse(output)
                self.assertEqual(s._raw_history, before)
                self.assertEqual([e.type for e in self.legacy], ["response_started", "error"])
                self.assertEqual(self.events[-1].public_error_code.name, realtime)
                data = self.legacy[-1].data
                self.assertEqual(data["public_error_code"], code or "provider_request_failed")
                self.assertEqual((self.events[-1].retryable, data["retryable"]), (retry, retry))
                self.assertEqual(self.events[-1].safe_message, data["safe_message"])
            self.assertEqual([e.type.name for e in self.events], expected)
            self.assertEqual({e.session_id for e in self.events}, {s.session_id})
            for key in ("turn_id", "generation_id"):
                ids = {getattr(e, key) for e in self.events}
                self.assertNotIn(None, ids)
                self.assertEqual(len(ids), 1)
            sequence = [int(e.sequence) for e in self.events]
            self.assertEqual(sequence, sorted(set(sequence)))
            self.check_events()
            self.assertFalse(self.diagnostics())

    def test_raw_display(self):
        for p, entry in itertools.product(MODELS, ENTRIES):
            with self.subTest(provider=p, entry=entry):
                body = " [smile]\r\n" + PART + " "
                self.raw(entry, chunks(p, [body]) + [tail(p, 8)], provider=p,
                         answer=body, outcome="completed")

    def test_raw_terminal_matrix(self):
        failure = "provider_request_failed"
        cases = {
            "empty": ([chat(" ", "stop")], dict(code="empty_response")),
            "length": ([chat(PART, "length")], dict(reason="length", code=failure)),
            "unknown": ([chat(PART)], dict(reason="unknown", code=failure)),
            "conflict": ([chat(PART, "stop"), chat(reason="length")],
                         dict(reason="unknown", code=failure)),
            "tool": ([chat(PART, "stop", tool_calls=[DETAIL])], dict(reason="unknown", code=failure)),
            "refusal": ([chat(PART, "stop", refusal=DETAIL)],
                        dict(reason="refused", outcome="rejected", realtime="REJECTED")),
            "filter": ([chat(PART, "content_filter")],
                       dict(reason="content_filter", outcome="blocked", realtime="REJECTED")),
            "late": ([chat(PART, "stop"), TimeoutError(DETAIL)], dict(reason="error", code="timeout")),
            "overflow": ([chat(PART), chat("x" * 16777216)], dict(code=failure, reason="error")),
            "restore": ([], dict(restore=True, reason="error", code="unsupported_capability",
                                 realtime="UNSUPPORTED")),
            "cleanup": ([chat(PART, "stop")], dict(cleanup=TimeoutError(DETAIL),
                                                   reason="error", code="timeout")),
        }
        for entry, name in itertools.product(ENTRIES, cases):
            with self.subTest(entry=entry, case=name):
                items, options = cases[name]
                self.raw(entry, items, **options)

    def test_raw_exception_matrix(self):
        for error, code, realtime, transient in (
            (TimeoutError, "timeout", "PROVIDER_ERROR", True),
            (ConnectionError, "provider_unavailable", "UNAVAILABLE", True),
            (PermissionError, "authentication_required", "PROVIDER_ERROR", False),
            (InterruptedError, "request_cancelled", "CANCELLED", True),
            (ValueError, "invalid_request", "INVALID_REQUEST", False),
            (TypeError, "invalid_request", "INVALID_REQUEST", False),
            (RuntimeError, "provider_request_failed", "PROVIDER_ERROR", True),
        ):
            for entry, received, variant in itertools.product(ENTRIES, (False, True), (0, 1)):
                with self.subTest(error=error, entry=entry, received=received, variant=variant):
                    message = DETAIL if variant else "permission timeout cancelled"
                    items = ([chat(PART)] if received else []) + [error(message)]
                    self.raw(entry, items, reason="error", code=code, realtime=realtime,
                             retry=transient and not received)

    def test_raw_control_terminals(self):
        with patch.object(factory, "_generation_capabilities", enabled):
            for action, entry in itertools.product(("close", "reset", "interrupt"), ENTRIES):
                with self.subTest(action=action, entry=entry):
                    s = self.fx.session("openai")
                    self.listen(s)

                    def source():
                        yield chat(PART)
                        getattr(s, action)()
                        yield chat("late", "stop")

                    s._llm.client.response = source()
                    if entry == "ask_result":
                        result = s.ask_result(INPUT)
                        self.assertEqual(result.public_error_code,
                                         "session_closed" if action == "close" else "request_cancelled")
                        self.assertFalse(result.retryable)
                        self.assertIsNone(result.text)
                    else:
                        with self.assertRaises(facade.FacadeError):
                            next(iter(getattr(s, entry)(INPUT)))
                    names = [e.type.name for e in self.events]
                    self.assertEqual(names.count("INTERRUPT_REQUESTED"), int(action == "interrupt"))
                    self.assertEqual(names.count("SESSION_CLOSED"), int(action == "close"))
                    self.assertEqual(names.count("TURN_INTERRUPTED"), int(action != "close"))
                    self.assertFalse(set(names) & {"RESPONSE_DELTA", "RESPONSE_COMPLETED",
                                                   "TURN_COMPLETED", "TURN_FAILED"})
                    self.assertEqual(len(s._llm.client.payloads), 1)
                    self.check_events()


class ResourceSafetyTests(unittest.TestCase):
    """Exercise the public factory with the real loader and synthetic resources."""

    markers = {name: "probe-" + name + "-r1" for name in
               ("root", "preset", "character", "input", "output", "description", "filename")}

    def setUp(self):
        self.fx = direct.DirectOnlyTests()
        self.addCleanup(self.fx.doCleanups)
        self.fx.setUp()
        self.enterContext(patch.object(facade, "_load_facade_config", direct.CONFIG))
        loader = importlib.import_module("config.loader")

        self.root = Path(self.enterContext(TemporaryDirectory(prefix=self.markers["root"])))
        self.preset = self.root / "presets" / "ok.json"
        self.preset.parent.mkdir()
        self.write_preset({})
        self.demo = self.root / "characters" / "demo"
        self.demo.mkdir(parents=True)
        for name, value in (("profile.json", "{}"), ("system.txt", "demo"), ("vts_hotkeys.json", "{}")):
            (self.demo / name).write_text(value, encoding="utf8")

        self.spies = {}
        for owner, name in ((loader, "load_preset_file"), (loader, "load_character_data"),
                            (factory, "create_llm"), (facade, "_GenerationRequestContext")):
            self.spies[name] = self.enterContext(patch.object(owner, name, wraps=getattr(owner, name)))
        self.records = []
        handler = logging.Handler()
        handler.emit = self.records.append
        logger = logging.getLogger()
        logger.addHandler(handler)
        self.addCleanup(logger.removeHandler, handler)
        self.enterContext(patch.object(logger, "level", logging.DEBUG))

    def write_preset(self, values):
        self.preset.write_text(json.dumps(values), encoding="utf8")

    def detect(self, out, err, exc):
        diagnostic = {
            "stdout": out.getvalue(), "stderr": err.getvalue(),
            "logging": "".join(logging.Formatter().format(r) + repr((r.msg, r.args))
                               for r in self.records),
        }
        pending, seen = [exc], set()
        while pending:
            current = pending.pop()
            if current is None or id(current) in seen:
                continue
            seen.add(id(current))
            for key, value in (
                ("args", repr(current.args)), ("str", str(current)), ("repr", repr(current)),
                ("attributes", repr(vars(current))), ("trace", "".join(traceback.format_exception(current))),
            ):
                diagnostic[key] = diagnostic.get(key, "") + value
            pending.extend((current.__cause__, current.__context__))
        return {key: sorted(k for k, token in self.markers.items() if token in text)
                for key, text in diagnostic.items() if any(m in text for m in self.markers.values())}

    def test_detector_controls(self):
        for name, value in self.markers.items():
            with self.subTest(marker=name):
                self.records.clear()
                self.records.append(logging.LogRecord("r1", logging.ERROR, "", 0, "%s", (value,), None))
                exc = ValueError(value)
                exc.detail = value
                exc.__context__ = exc
                hits = self.detect(io.StringIO(value), io.StringIO(value), exc)
                self.assertEqual(hits, {k: [name] for k in (
                    "stdout", "stderr", "logging", "args", "str", "repr", "attributes", "trace")})

    def check_load(self, mode=None, preset="ok", character="demo", *, char_calls=1,
                   languages=None, missing=False):
        for spy in self.spies.values():
            spy.reset_mock()
        self.records.clear()
        out, err = io.StringIO(), io.StringIO()
        options = dict(preset=preset, character_name=character, project_root=self.root)
        exc = None
        with redirect_stdout(out), redirect_stderr(err):
            if mode is None:
                config = facade._load_facade_config(**options)
            else:
                exc = capture(lambda: facade.create_text_chat_session(
                    **options, provider="openai", response_mode=mode))
        hits = self.detect(out, err, exc)
        self.assertEqual([s.call_count for s in self.spies.values()], [1, char_calls, 0, 0])
        self.assertFalse(self.fx.clients)
        if mode is None:
            self.assertEqual((config.input_language_code, config.output_language_code), languages)
            if missing:
                self.assertEqual((config.character_profile, config.system_prompt, config.vts_hotkeys),
                                 ({}, "", {}))
        else:
            self.assertIs(type(exc), facade.FacadeConfigError)
            self.assertTrue(exc.__cause__ is None and exc.__context__ is None)
        self.assertFalse(hits)

    def test_language_rejection(self):
        for mode, key in itertools.product(("character", "raw"), ("input", "output")):
            with self.subTest(mode=mode, key=key):
                values = dict(input_language_code="ja", output_language_code="en", input_voice_enabled=True)
                values[key + "_language_code"] = self.markers[key]
                self.write_preset(values)
                self.check_load(mode)

    def test_language_defaults(self):
        for i, (values, expected) in enumerate((
            ({}, ("ja", "ja")),
            ({"input_language_code": "en"}, ("en", "ja")),
            ({"output_language_code": "en"}, ("ja", "en")),
            *[(dict(input_language_code=a, output_language_code=b), result)
              for a, b, result in (
                  ("ja", "en", ("ja", "en")), (" EN ", " Ja ", ("en", "ja")),
                  ("", "", ("ja", "en")), ("  ", "  ", ("ja", "en")),
                  (None, None, ("ja", "en")), (0, False, ("ja", "en")),
                  (self.markers["input"], self.markers["output"], ("ja", "en")),
              )],
        )):
            with self.subTest(case=i):
                self.write_preset(values)
                self.check_load(languages=expected)

    def test_real_long_names(self):
        for mode, stage in itertools.product(("character", "raw"), ("preset", "character")):
            with self.subTest(mode=mode, stage=stage):
                self.check_load(mode, **{stage: self.markers[stage] + "x" * 300},
                                char_calls=int(stage == "character"))

    def test_lookup_os_errors(self):
        for mode, stage, kind in itertools.product(
                ("character", "raw"), ("preset", "character"), (OSError, PermissionError)):
            with self.subTest(mode=mode, stage=stage, kind=kind):
                name = self.markers[stage]
                if stage == "preset":
                    method, target = "is_file", self.preset.parent / (name + ".json")
                else:
                    method, target = "is_dir", self.demo.parent / name
                original = getattr(Path, method)
                number = errno.ENAMETOOLONG if kind is OSError else errno.EACCES
                fault = Mock(side_effect=kind(number, self.markers["description"],
                                              str(self.root / self.markers["filename"] / name)))

                def lookup(path):
                    if path == target:
                        return fault()
                    return original(path)

                with patch.object(Path, method, lookup):
                    try:
                        self.check_load(mode, **{stage: name}, char_calls=int(stage == "character"))
                    finally:
                        fault.assert_called_once_with()

    def test_resource_controls(self):
        for stage, case in itertools.product(("preset", "character"), ("missing", "invalid", "json")):
            with self.subTest(stage=stage, case=case):
                path = self.preset if stage == "preset" else self.demo / "profile.json"
                name = self.markers[stage]
                if case == "invalid":
                    name += "/invalid"
                if case == "json":
                    path.write_text("{" + name, encoding="utf8")
                    name = "ok" if stage == "preset" else "demo"
                try:
                    self.check_load("character", **{stage: name}, char_calls=int(stage == "character"))
                finally:
                    path.write_text("{}", encoding="utf8")
        self.write_preset({"vts_enabled": True})
        self.check_load("character")
        self.write_preset({})
        (self.demo.parent / "empty").mkdir()
        self.check_load(character="empty", languages=("ja", "ja"), missing=True)
