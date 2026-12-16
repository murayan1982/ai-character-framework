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
from framework.text_generation_settings import TextGenerationSettings, UnsupportedGenerationLimit
from llm import factory
from llm.openai_engine import OpenAIEngine
from registry.llm import LLM_CATALOG


LUNA = "gpt-6-luna"


class FakeClient:
    def __init__(self, *, api_key):
        self.requests = []
        self.parts = ["reply"]
        self.failure = None
        self.barrier = None
        self.chat = SimpleNamespace(completions=self)

    def create(self, **kwargs):
        if self.barrier is not None:
            self.barrier.wait(timeout=5)
        # Snapshot the history before the engine appends the assistant response.
        self.requests.append(deepcopy(kwargs))
        if self.failure:
            raise self.failure
        return [
            SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content=part))])
            for part in self.parts
        ]


class OpenAIGenerationTests(unittest.TestCase):
    def setUp(self):
        self.catalog = deepcopy(LLM_CATALOG)
        self.secrets = SimpleNamespace(OPENAI_API_KEY="fake-private-key")
        self.client = Mock(side_effect=FakeClient)
        modules = patch.dict(sys.modules, {
            "openai": SimpleNamespace(OpenAI=self.client),
            "config.secrets": self.secrets,
        })
        modules.start()
        self.addCleanup(modules.stop)

    def tearDown(self):
        self.assertEqual(LLM_CATALOG, self.catalog)
        self.assertEqual(calibration.MAX_TOKENS_NORMAL, 1000)

    def session(self, model=LUNA, **kwargs):
        config = SimpleNamespace(
            app_preset="text_chat", character_name="demo",
            input_language_code="ja", output_language_code="en",
        )
        with patch.object(facade, "_load_facade_config", return_value=config), patch.object(
            facade, "_build_system_instruction", return_value="system"
        ):
            return facade.create_text_chat_session(provider="openai", model=model, **kwargs)

    def test_luna_facade_request_exact_keys_and_values(self):
        cases = [({}, 1000), ({"max_output_tokens": None}, 1000)]
        cases.extend(({"max_output_tokens": n}, n) for n in (1, 1000, 8192, 128000))
        for kwargs, expected in cases:
            with self.subTest(kwargs=kwargs):
                session = self.session(**kwargs)
                self.assertEqual(list(session.ask_stream("question")), ["reply"])
                self.assertEqual(session._llm.client.requests, [{
                    "model": LUNA,
                    "messages": [
                        {"role": "system", "content": "system"},
                        {"role": "user", "content": "question"},
                    ],
                    "stream": True,
                    "reasoning_effort": "none",
                    "max_completion_tokens": expected,
                }])

    def test_capabilities_are_exact_and_provider_specific(self):
        self.assertEqual(factory._generation_capabilities("openai", LUNA),
                         factory.GenerationCapabilities(128000, False))
        for provider in ("google", "xai"):
            self.assertEqual(factory._generation_capabilities(provider, LUNA),
                             factory.GenerationCapabilities())
        self.assertEqual(LLM_CATALOG["openai_fast"]["model"], LUNA)

    def test_rejection_before_engine_load(self):
        with patch.object(factory, "_load_engine_class") as load:
            for model in ("unknown", "gpt-4o-mini", LUNA + "-preview", "x" + LUNA, LUNA.upper()):
                with self.subTest(model=model), self.assertRaises(facade.FacadeProviderError):
                    self.session(model, max_output_tokens=1000)
            with self.assertRaises(facade.FacadeProviderError):
                self.session(None, max_output_tokens=128001)
            for kwargs in ({"max_output_tokens": 128001}, {"response_mode": "raw"}):
                with self.assertRaises(facade.FacadeProviderError):
                    self.session(**kwargs)
            with self.assertRaises(UnsupportedGenerationLimit):
                factory.create_llm("openai", "system", LUNA,
                                   settings=TextGenerationSettings(max_output_tokens=128001))
            load.assert_not_called()
        self.client.assert_not_called()

    def test_direct_constructor_rejects_before_client(self):
        over = TextGenerationSettings(max_output_tokens=128001)
        for model, settings, error in (
            (LUNA, over, UnsupportedGenerationLimit),
            ("unknown", TextGenerationSettings(max_output_tokens=1), UnsupportedGenerationLimit),
            (LUNA, TextGenerationSettings(response_mode="raw"), ValueError),
            (LUNA, "fake-private-value", TypeError),
            (LUNA, SimpleNamespace(max_output_tokens_explicit=False, response_mode="character"),
             TypeError),
        ):
            with self.subTest(model=model), self.assertRaises(error) as caught:
                OpenAIEngine("private-prompt", model, settings=settings)
            for secret in ("fake-private", "private-prompt", "128001"):
                self.assertNotIn(secret, str(caught.exception))
        self.assertEqual(over.max_output_tokens, 128001)
        with self.assertRaises(TypeError):
            OpenAIEngine("system", LUNA, over)
        self.client.assert_not_called()

    def test_missing_key_contract(self):
        self.secrets.OPENAI_API_KEY = ""
        with self.assertRaisesRegex(EnvironmentError, r"^OPENAI_API_KEY is not defined\.$"):
            OpenAIEngine("system", LUNA)
        self.client.assert_not_called()

    def test_legacy_two_argument_requests(self):
        for model in ("gpt-4o-mini", "unknown", LUNA + "-preview"):
            with self.subTest(model=model):
                engine = OpenAIEngine("system", model)
                self.assertEqual(list(engine.ask_stream("input")), [("reply", [])])
                self.assertEqual(engine.client.requests, [{
                    "model": model,
                    "messages": engine.history[:2],
                    "temperature": calibration.LLM_TEMPERATURE,
                    "max_tokens": 1000,
                    "stream": True,
                }])

    def test_stream_emotions_history_and_reset(self):
        engine = OpenAIEngine("system", LUNA, settings=TextGenerationSettings(max_output_tokens=8192))
        engine.client.parts = ["Hi", None, "", "[hap", "py] there"]
        self.assertEqual(list(engine.ask_stream("first")), [("Hi", []), (" there", ["happy"])])
        self.assertEqual(engine.history[-1], {"role": "assistant", "content": "Hi[happy] there"})
        list(engine.ask_stream("second"))
        self.assertEqual(engine.client.requests[1]["messages"], engine.history[:-1])
        engine.reset_session()
        self.assertEqual(engine.history, [{"role": "system", "content": "system"}])
        list(engine.ask_stream("third"))
        self.assertEqual(len(engine.client.requests[-1]["messages"]), 2)
        self.assertEqual(engine.client.requests[-1]["max_completion_tokens"], 8192)

    def test_alternating_and_concurrent_sessions(self):
        sessions = [self.session(), self.session(max_output_tokens=8192)]
        for session in sessions * 2:
            self.assertEqual(session.ask("turn"), "reply")
        barrier = Barrier(2)
        for session in sessions:
            session._llm.client.barrier = barrier
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda s: s.ask("parallel"), sessions))
        self.assertEqual(results, ["reply", "reply"])
        for session, limit in zip(sessions, (1000, 8192)):
            requests = session._llm.client.requests
            self.assertEqual([r["max_completion_tokens"] for r in requests], [limit] * 3)
            self.assertEqual([len(r["messages"]) for r in requests], [2, 4, 6])

    def test_sdk_failure_no_retry_or_model_change(self):
        engine = OpenAIEngine("system", LUNA)
        engine.client.failure = TypeError("fake-private-key private-prompt")
        with self.assertRaises(RuntimeError) as caught:
            list(engine.ask_stream("private-prompt"))
        self.assertNotIn("fake-private-key", str(caught.exception))
        self.assertNotIn("private-prompt", str(caught.exception))
        self.assertEqual(len(engine.client.requests), 1)
        self.assertEqual(engine.client.requests[0]["model"], LUNA)
        self.assertEqual(engine.client.requests[0]["max_completion_tokens"], 1000)

    def test_imports_in_clean_process(self):
        code = """
import sys
import llm.factory
assert "framework" not in sys.modules
import llm.openai_engine
import framework
assert len(framework.__all__) == 127
for name in ("openai", "config.secrets", "dotenv", "google.genai", "xai_sdk"):
    assert name not in sys.modules, name
"""
        subprocess.run([sys.executable, "-B", "-c", code],
                       cwd=Path(__file__).resolve().parents[1], check=True)
