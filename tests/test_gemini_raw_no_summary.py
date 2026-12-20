"""Offline Gemini summary checks through the public text facade."""

import socket
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import framework
from config.calibration import LLM_TEMPERATURE
from framework import facade
from framework.text_chat_result import TextChatUsage
from llm import factory
from llm.gemini_engine import GeminiEngine


MODEL = "gemini-3.1-flash-lite"
MOODS = ("Technical and focused", "Casual and friendly")
SUMMARY = (
    "Summarize the current relationship atmosphere with the user "
    "in one short English sentence. "
    "Example: 'Casual and friendly' or 'Technical and focused'."
)
CAPABILITIES = factory._generation_capabilities


def raw_capabilities(provider, model):
    capabilities = CAPABILITIES(provider, model)
    if provider == "google" and model == MODEL:
        return capabilities._replace(raw=True)
    return capabilities


def chunk(text, reason=None):
    content = SimpleNamespace(parts=[SimpleNamespace(text=text)])
    candidate = SimpleNamespace(index=0, finish_reason=reason, content=content)
    return SimpleNamespace(text=text, candidates=[candidate])


class Stream:
    def __init__(self, serial, partial):
        usage = SimpleNamespace(prompt_token_count=serial, candidates_token_count=2,
                                total_token_count=serial + 2)
        self.items = iter([
            chunk(f" [smile]応答{serial}"),
            TimeoutError("dummy") if partial else chunk("\n末尾 \t"),
            chunk("", "STOP"),
            SimpleNamespace(text=None, candidates=[], usage_metadata=usage),
        ])
        self.lifecycle = []

    def __iter__(self):
        return self

    def __next__(self):
        try:
            item = next(self.items)
        except StopIteration:
            self.lifecycle.append("end")
            raise
        if isinstance(item, Exception):
            self.lifecycle.append("partial")
            raise item
        return item

    def close(self):
        self.lifecycle.append("close")


OMITTED = object()


class Content:
    def __init__(self, *, role, parts):
        self.role = role
        self.parts = parts


class Part:
    def __init__(self, *, text):
        self.text = text


class Chat:
    def __init__(self, client, identity):
        self.client = client
        self.identity = identity
        self.streams = []
        self.reads = 0

    def get_history(self, *, curated):
        if curated is not True or self.history is OMITTED:
            self.client.owner.trap()
        self.reads += 1
        return self.history

    def send_message_stream(self, text):
        client = self.client
        self.restored = (None if self.history is OMITTED else
                         [(item.role, [part.text for part in item.parts]) for item in self.history])
        client.events.append(("generate", self.identity, text))
        client.owner.serial += 1
        failure = client.failure
        if failure != "summary":
            client.failure = None
        if failure == "send":
            raise TimeoutError("dummy")
        stream = Stream(client.owner.serial, failure == "partial")
        self.streams.append(stream)
        return stream

    def send_message(self, text):
        client = self.client
        client.events.append(("summary", self.identity, text))
        client.summaries += 1
        if client.raw:
            client.owner.trap()
        if client.failure == "summary":
            client.failure = None
            raise TimeoutError("dummy")
        return SimpleNamespace(text=MOODS[client.summaries - 1])


class Client:
    def __init__(self, owner, raw):
        self.owner = owner
        self.raw = raw
        self.chats = self
        self.created = []
        self.events = []
        self.summaries = 0
        self.failure = None

    def create(self, *, model, config, history=OMITTED):
        chat = Chat(self, len(self.created))
        chat.history = history
        if (not self.raw or not self.created) and history is not OMITTED:
            self.owner.trap()
        self.created.append(chat)
        self.events.append(("create", chat.identity, model, dict(config)))
        return chat


class GeminiSummaryTests(unittest.TestCase):
    def setUp(self):
        self.serial = 0
        self.clients = []
        self.trap = Mock(side_effect=AssertionError("unexpected SDK or network call"))
        self.addCleanup(self.trap.assert_not_called)
        for obj, name in ((socket, "getaddrinfo"), (socket.socket, "connect"),
                          (socket.socket, "connect_ex"), (socket.socket, "sendto")):
            self.enterContext(patch.object(obj, name, self.trap))
        self.sdk = Mock(side_effect=self.new_client)
        genai = SimpleNamespace(Client=self.sdk, types=SimpleNamespace(Content=Content, Part=Part))
        self.enterContext(patch.dict(sys.modules, {
            "google": SimpleNamespace(genai=genai),
            "google.genai": genai,
            "openai": SimpleNamespace(OpenAI=self.trap, AsyncOpenAI=self.trap),
            "xai_sdk": SimpleNamespace(Client=self.trap),
            "config.secrets": SimpleNamespace(GOOGLE_API_KEY="fake", OPENAI_API_KEY="fake",
                                              XAI_API_KEY="fake"),
        }))
        config = SimpleNamespace(app_preset="text_chat", character_name="demo",
                                 input_language_code="ja", output_language_code="en")
        self.enterContext(patch.object(facade, "_load_facade_config", return_value=config))
        self.enterContext(patch.object(facade, "_build_system_instruction", return_value="demo"))

    def new_client(self, *, api_key):
        self.assertEqual(api_key, "fake")
        client = Client(self, self.raw)
        self.clients.append(client)
        return client

    def tearDown(self):
        self.assertEqual(self.sdk.call_count, len(self.clients))
        chats = [chat for client in self.clients for chat in client.created]
        self.assertEqual(len(set(chats)), len(chats))
        for client in self.clients:
            self.assertEqual(client.events, client.expected)
            if client.raw:
                self.assertEqual(client.summaries, 0)

    def session(self, raw=True, limit=8192, model=MODEL):
        self.raw = raw
        count = len(self.clients)
        session = framework.create_text_chat_session(
            provider="google", model=model, max_output_tokens=limit,
            response_mode="raw" if raw else "character")
        self.assertEqual(len(self.clients), count + 1)
        engine = session._llm
        self.assertIsInstance(engine, GeminiEngine)
        client = self.clients[-1]
        client.pairs = []
        self.assertIs(engine.client, client)
        client.config = dict(system_instruction="demo", temperature=LLM_TEMPERATURE,
                             max_output_tokens=limit)
        client.expected = [("create", 0, MODEL, client.config)]
        self.assertEqual(client.events, client.expected)
        self.assertIs(engine.chat, client.created[0])
        self.assertEqual((engine.turn_count, engine.current_mood), (0, "Normal"))
        return session

    def enable_raw(self):
        self.enterContext(patch.object(factory, "_generation_capabilities", raw_capabilities))

    def request(self, session, method="ask_result", failure=None):
        engine = session._llm
        client = engine.client
        original = engine.chat
        state = engine.turn_count, engine.current_mood
        identity = len(client.created)
        serial = self.serial + 1
        text = f" \t[happy]質問{serial}\n次行 "
        body = f" [smile]応答{serial}\n末尾 \t"
        client.failure = failure
        client.expected.extend([("create", identity, MODEL, client.config),
                                ("generate", identity, text)])
        output = getattr(session, method)(text)
        if method == "ask_stream":
            self.assertEqual(next(output), body)
            self.assertEqual(client.created[-1].streams[0].lifecycle, ["end", "close"])
            self.assertEqual(list(output), [])
        elif method == "ask":
            self.assertEqual(output, body)
        elif failure:
            self.assertEqual((output.outcome, output.finish_reason, output.public_error_code,
                              output.retryable, output.text, output.usage),
                             ("failed", "error", "timeout", failure == "send", None, None))
        else:
            self.assertEqual((output.outcome, output.finish_reason, output.text, output.usage),
                             ("completed", "stop", body, TextChatUsage(serial, 2, serial + 2)))
        self.assertEqual(client.events, client.expected)
        self.assertEqual(client.summaries, 0)
        self.assertIs(engine.chat, original)
        self.assertEqual(original.streams, [])
        self.assertIs(original.history, OMITTED)
        trial = client.created[identity]
        expected = [(role, [value]) for pair in client.pairs
                    for role, value in zip(("user", "model"), pair)]
        self.assertEqual(trial.restored, expected or None)
        self.assertEqual(trial.reads, int(bool(expected)))
        if expected:
            self.assertTrue(all(trial.history is not prior.history
                                for prior in client.created[:identity]))
        if not failure:
            client.pairs.append((text, body))
        self.assertEqual((engine.turn_count, engine.current_mood), state)
        streams = client.created[identity].streams
        if failure == "send":
            self.assertEqual(streams, [])
        else:
            self.assertEqual(len(streams), 1)
            self.assertEqual(streams[0].lifecycle, [failure or "end", "close"])

    def series(self, method):
        self.enable_raw()
        session = self.session()
        for turn in range(1, 22):
            with self.subTest(turn=turn):
                self.request(session, method)
        self.assertEqual(len(session._llm.client.created), 22)

    def test_raw_21_ask_result(self):
        self.series("ask_result")

    def test_raw_21_ask(self):
        self.series("ask")

    def test_raw_21_ask_stream(self):
        self.series("ask_stream")

    def test_raw_seeded_turn_and_mood(self):
        self.enable_raw()
        for method in ("ask_result", "ask", "ask_stream"):
            for count in (10, 20):
                with self.subTest(method=method, count=count):
                    session = self.session()
                    session._llm.turn_count = count
                    session._llm.current_mood = MOODS[0]
                    self.request(session, method)

    def test_raw_reset_and_repeated_generation(self):
        self.enable_raw()
        session = self.session()
        engine = session._llm
        client = engine.client
        settings = session._settings
        for turn in range(1, 23):
            with self.subTest(turn=turn):
                if turn == 12:
                    session.reset()
                    client.pairs.clear()
                    client.expected.append(("create", 12, MODEL, client.config))
                    self.assertEqual(client.events, client.expected)
                    self.assertIs(engine.chat, client.created[12])
                    self.assertEqual((engine.turn_count, engine.current_mood), (0, "Normal"))
                self.assertIs(session._settings, settings)
                self.assertIs(engine._settings, settings)
                self.request(session)
        self.assertEqual(len(client.created), 24)

    def test_raw_failure_then_new_request(self):
        self.enable_raw()
        for failure in ("send", "partial"):
            with self.subTest(failure=failure):
                session = self.session()
                self.request(session, failure=failure)
                self.request(session)

    def test_raw_interleaved_sessions(self):
        self.enable_raw()
        sessions = self.session(), self.session(limit=65536)
        for turn in range(1, 12):
            for index, session in enumerate(sessions):
                with self.subTest(turn=turn, session=index):
                    self.request(session)
                    other = sessions[1 - index]._llm
                    self.assertIs(other.chat, other.client.created[0])
                    self.assertEqual((other.turn_count, other.current_mood), (0, "Normal"))
                    self.assertEqual(other.client.events, other.client.expected)

    def character(self, fail_summary):
        session = self.session(raw=False)
        engine = session._llm
        client = engine.client
        if fail_summary:
            client.failure = "summary"
        mood = "Normal"
        identity = 0
        for turn in range(1, 12 if fail_summary else 22):
            with self.subTest(turn=turn):
                text = f"会話{turn}"
                expected = text
                if turn in (11, 21):
                    self.assertEqual(engine.turn_count, 10)
                    client.expected.append(("summary", identity, SUMMARY))
                    mood = "Normal" if fail_summary else MOODS[identity]
                    identity += 1
                    client.expected.append(("create", identity, MODEL, client.config))
                    if not fail_summary:
                        expected = f"(Context: Current relationship/mood is '{mood}')\n{text}"
                client.expected.append(("generate", identity, expected))
                self.assertEqual(session.ask(text), f" 応答{turn}\n末尾 \t")
                self.assertEqual(client.events, client.expected)
                self.assertIs(engine.chat, client.created[identity])
                self.assertEqual(engine.turn_count, (turn - 1) % 10 + 1)
                self.assertEqual(engine.current_mood, mood)
                self.assertEqual(client.summaries, identity)

    def test_character_summary_at_11_and_21(self):
        self.character(False)

    def test_character_summary_failure_compatibility(self):
        self.character(True)

    def test_public_raw_remains_disabled(self):
        for model in (MODEL, MODEL + "-preview"):
            with self.subTest(model=model):
                self.assertFalse(factory._generation_capabilities("google", model).raw)
                with self.assertRaisesRegex(facade.FacadeProviderError,
                                            "^Unsupported text generation settings$"):
                    self.session(model=model)
                self.sdk.assert_not_called()
