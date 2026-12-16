import subprocess
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from pathlib import Path
from threading import Barrier
from types import SimpleNamespace
from unittest.mock import Mock, patch

from config import calibration
from framework import facade
from framework.text_generation_settings import TextGenerationSettings
from llm import factory
from llm.gemini_engine import GeminiEngine
from registry.llm import LLM_CATALOG


MODEL = "gemini-3.1-flash-lite"
PREVIEW = MODEL + "-preview"


class FakeChat:
    def __init__(self):
        self.summaries = []
        self.streams = []
        self.barrier = None

    def send_message(self, prompt):
        self.summaries.append(prompt)
        return SimpleNamespace(text=" Friendly ")

    def send_message_stream(self, text):
        if self.barrier is not None:
            self.barrier.wait(timeout=5)
        self.streams.append(text)
        return [SimpleNamespace(text=s) for s in ("Hi", "", None, "[hap", "py] there")]


class FakeClient:
    def __init__(self, *, api_key):
        self.chats = self
        self.requests = []

    def create(self, **kwargs):
        self.requests.append(deepcopy(kwargs))
        return FakeChat()


class GeminiGenerationTests(unittest.TestCase):
    def setUp(self):
        self.catalog = deepcopy(LLM_CATALOG)
        self.client = Mock(side_effect=FakeClient)
        sdk = SimpleNamespace(Client=self.client)
        self.secrets = SimpleNamespace(GOOGLE_API_KEY="fake-key")
        modules = patch.dict(sys.modules, {
            "google": SimpleNamespace(genai=sdk),
            "google.genai": sdk,
            "config.secrets": self.secrets,
        })
        modules.start()
        self.addCleanup(modules.stop)

    def tearDown(self):
        self.assertEqual(LLM_CATALOG, self.catalog)
        self.assertEqual(calibration.MAX_TOKENS_NORMAL, 1000)

    def session(self, provider="gemini", model=None, **kwargs):
        config = SimpleNamespace(
            app_preset="text_chat", character_name="demo",
            input_language_code="ja", output_language_code="en",
        )
        with patch.object(facade, "_load_facade_config", return_value=config), patch.object(
            facade, "_build_system_instruction", return_value="system"
        ):
            return facade.create_text_chat_session(provider=provider, model=model, **kwargs)

    def check_configs(self, engine, limit, count, model=MODEL):
        expected = {"model": model, "config": {
            "system_instruction": "system",
            "temperature": calibration.LLM_TEMPERATURE,
            "max_output_tokens": limit,
        }}
        self.assertEqual(engine.client.requests, [expected] * count)

    def test_exact_capabilities(self):
        resolve = factory._generation_capabilities
        self.assertEqual(LLM_CATALOG["gemini_fast"], {"provider": "google", "model": MODEL})
        self.assertEqual(resolve("google", PREVIEW), factory.GenerationCapabilities(65536, False))
        self.assertEqual(resolve("google", MODEL), factory.GenerationCapabilities(65536, False))
        self.assertEqual(resolve("openai", "gpt-6-luna"), factory.GenerationCapabilities(128000, False))
        for provider in ("openai", "xai", "gemini"):
            self.assertEqual(resolve(provider, MODEL), factory.GenerationCapabilities())
        for model in ("unknown", MODEL + "-extra", "x" + MODEL, MODEL.upper()):
            self.assertEqual(resolve("google", model), factory.GenerationCapabilities())

    def test_facade_creation(self):
        cases = [({}, 1000), ({"max_output_tokens": None}, 1000)]
        cases.extend(({"max_output_tokens": n}, n) for n in (1, 1000, 8192, 65536))
        for provider, model in (("gemini", None), ("google", MODEL), ("google", PREVIEW)):
            for kwargs, limit in cases:
                with self.subTest(provider=provider, kwargs=kwargs):
                    session = self.session(provider, model, **kwargs)
                    self.assertEqual((session.info.provider, session.info.model), ("google", model or MODEL))
                    self.check_configs(session._llm, limit, 1, model or MODEL)

    def test_legacy_constructors_and_stream(self):
        for engine in (GeminiEngine("system", "old"), factory.create_llm("google", "system", "old")):
            self.assertEqual((engine.provider_name, engine.model_name), ("google", "old"))
            self.check_configs(engine, 1000, 1, "old")
            self.assertEqual(list(engine.ask_stream("hello")), [("Hi", []), (" there", ["happy"])])
            self.assertEqual(engine.chat.streams, ["hello"])
            self.assertEqual(engine.chat.summaries, [])
        with self.assertRaises(TypeError):
            GeminiEngine("system", MODEL, TextGenerationSettings())

    def test_invalid_settings_before_client(self):
        for model, settings, error in (
            (MODEL, TextGenerationSettings(max_output_tokens=65537), ValueError),
            (MODEL, TextGenerationSettings(max_output_tokens=10**100), ValueError),
            (MODEL, TextGenerationSettings(response_mode="raw"), ValueError),
            ("unknown", TextGenerationSettings(max_output_tokens=1000), ValueError),
            (MODEL, object(), TypeError),
        ):
            with self.subTest(model=model, settings=settings):
                with self.assertRaises(error):
                    GeminiEngine("system", model, settings=settings)
                with patch.object(factory, "_load_engine_class") as load:
                    with self.assertRaises(error):
                        factory.create_llm("google", "system", model, settings=settings)
                    load.assert_not_called()
        self.client.assert_not_called()

    def test_facade_rejects_before_loading(self):
        with patch.object(factory, "_load_engine_class") as load:
            for kwargs in ({"max_output_tokens": 65537}, {"response_mode": "raw"},
                           {"model": MODEL + "-extra", "max_output_tokens": 1}):
                with self.assertRaises(facade.FacadeProviderError):
                    self.session(**kwargs)
            load.assert_not_called()
        self.client.assert_not_called()

    @patch.dict(LLM_CATALOG, grok_fast={"provider": "xai", "model": "grok-4-fast-non-reasoning"})
    def test_default_route_checks_grok_before_loading_gemini(self):
        with patch.object(factory, "_load_engine_class") as load, patch.object(
            factory, "_generation_capabilities", wraps=factory._generation_capabilities
        ) as resolve:
            with self.assertRaises(facade.FacadeProviderError):
                self.session(provider=None, max_output_tokens=8192)
            self.assertEqual([c.args[0] for c in resolve.call_args_list], ["google", "xai"])
            load.assert_not_called()
        self.client.assert_not_called()

    def test_missing_key(self):
        self.secrets.GOOGLE_API_KEY = ""
        with self.assertRaisesRegex(EnvironmentError, r"^GOOGLE_API_KEY is not defined\.$"):
            GeminiEngine("system", MODEL)
        self.client.assert_not_called()

    def test_mood_refresh_and_repeated_reset(self):
        engine = self.session(max_output_tokens=8192)._llm
        first = engine.chat
        list(engine.ask_stream("hello"))
        engine._refresh_session_with_mood()
        self.assertEqual(len(first.summaries), 1)
        self.assertEqual(engine.current_mood, "Friendly")
        self.assertIsNot(first, engine.chat)
        self.check_configs(engine, 8192, 2)
        for count in (3, 4):
            before = engine.chat
            engine.reset_session()
            self.assertIsNot(before, engine.chat)
            self.assertEqual((engine.turn_count, engine.current_mood), (0, "Normal"))
            self.check_configs(engine, 8192, count)

    def test_turn_eleven_recreates_chat(self):
        for options, limit in (({}, 1000), ({"max_output_tokens": 8192}, 8192)):
            engine = self.session(**options)._llm
            first = engine.chat
            for i in range(10):
                list(engine.ask_stream(str(i)))
            self.check_configs(engine, limit, 1)
            self.assertEqual(first.summaries, [])
            list(engine.ask_stream("eleven"))
            self.assertEqual((engine.turn_count, engine.current_mood), (1, "Friendly"))
            self.assertEqual(len(first.summaries), 1)
            self.assertIn("Summarize", first.summaries[0])
            self.assertEqual(first.streams, [str(i) for i in range(10)])
            self.assertEqual(engine.chat.streams, ["(Context: Current relationship/mood is 'Friendly')\neleven"])
            list(engine.ask_stream("twelve"))
            self.assertEqual(engine.chat.streams[-1], "twelve")
            self.assertEqual(engine.turn_count, 2)
            self.check_configs(engine, limit, 2)
            engine.reset_session()
            self.check_configs(engine, limit, 3)

    def test_session_isolation(self):
        a, b = self.session(), self.session(max_output_tokens=8192)
        other = a._llm.chat
        for session in (a, b, a, b):
            session.ask("turn")
        b.reset()
        self.assertIs(a._llm.chat, other)
        barrier = Barrier(2)
        for session in (a, b):
            session._llm.chat.barrier = barrier
        with ThreadPoolExecutor(max_workers=2) as pool:
            list(pool.map(lambda s: s.ask("parallel"), (a, b)))
        self.assertEqual(a._llm.chat.streams, ["turn", "turn", "parallel"])
        self.assertEqual(b._llm.chat.streams, ["parallel"])
        self.check_configs(a._llm, 1000, 1)
        self.check_configs(b._llm, 8192, 2)

    def test_clean_imports(self):
        code = """
import sys
import llm.factory
import llm.gemini_engine
assert "framework" not in sys.modules
import framework
assert len(framework.__all__) == 127
for name in ("google.genai", "config.secrets", "dotenv", "openai", "xai_sdk"):
    assert name not in sys.modules, name
"""
        subprocess.run([sys.executable, "-B", "-c", code],
                       cwd=Path(__file__).resolve().parents[1], check=True)
