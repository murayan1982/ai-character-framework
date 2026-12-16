import subprocess
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from pathlib import Path
from threading import Barrier
from types import SimpleNamespace as NS
from unittest.mock import Mock, call, patch

from config.calibration import LLM_TEMPERATURE
from framework import facade
from framework.text_generation_settings import TextGenerationSettings, UnsupportedGenerationLimit
from llm import factory
from llm.grok_engine import GrokEngine
from registry import llm as registry


MODEL = "grok-4.3"
OLD = ("grok-4-fast-non-reasoning", "grok-4-fast-reasoning")
GEMINI = "gemini-3.1-flash-lite"


def settings(limit):
    return TextGenerationSettings(max_output_tokens=limit)


def session(provider="grok", model=MODEL, **options):
    config = NS(app_preset="text_chat", character_name="demo",
                input_language_code="ja", output_language_code="en")
    with patch.object(facade, "_load_facade_config", return_value=config), patch.object(
        facade, "_build_system_instruction", return_value="system"
    ):
        return facade.create_text_chat_session(provider=provider, model=model, **options)


class FakeClient:
    def __init__(self, **kwargs):
        self.chat = NS(completions=self)
        self.requests = []
        self.parts = ["reply"]
        self.failure = self.barrier = None

    def create(self, **kwargs):
        self.requests.append(deepcopy(kwargs))
        if self.failure:
            raise self.failure
        if self.barrier:
            self.barrier.wait(timeout=5)
        return [NS(choices=[NS(delta=NS(content=p))]) for p in self.parts]


class GrokGenerationTests(unittest.TestCase):
    def setUp(self):
        self.key = NS(XAI_API_KEY="fake-xai-key")
        self.client = Mock(side_effect=FakeClient)
        modules = patch.dict(sys.modules, {
            "openai": NS(OpenAI=self.client), "config.secrets": self.key,
        })
        modules.start()
        self.addCleanup(modules.stop)

    def test_exact_capabilities(self):
        resolve = factory._generation_capabilities
        caps = factory.GenerationCapabilities
        self.assertEqual(resolve("xai", MODEL), caps(128000, False))
        self.assertEqual(resolve("openai", "gpt-6-luna"), caps(128000, False))
        self.assertEqual(resolve("google", GEMINI), caps(65536, False))
        for provider in ("openai", "google", "XAI", "grok"):
            self.assertEqual(resolve(provider, MODEL), caps())
        for model in (*OLD, MODEL.upper(), MODEL + "-beta", "x" + MODEL, MODEL + " "):
            self.assertEqual(resolve("xai", model), caps())

    def test_facade_request(self):
        cases = [({}, 1000), ({"max_output_tokens": None}, 1000)]
        cases.extend(({"max_output_tokens": n}, n) for n in (1, 1000, 8192, 65536, 128000))
        for provider in ("grok", "xai"):
            for options, expected in cases:
                with self.subTest(provider=provider, options=options):
                    self.client.reset_mock()
                    chat = session(provider, **options)
                    self.client.assert_called_once_with(
                        api_key="fake-xai-key", base_url="https://api.x.ai/v1"
                    )
                    self.assertEqual(chat.ask("input"), "reply")
                    self.assertEqual(chat._llm.client.requests, [{
                        "model": MODEL, "stream": True, "temperature": LLM_TEMPERATURE,
                        "max_completion_tokens": expected,
                        "messages": [{"role": "system", "content": "system"},
                                     {"role": "user", "content": "input"}],
                    }])

    def test_invalid_settings_before_import_or_load(self):
        cases = [
            (MODEL, settings(128001), UnsupportedGenerationLimit),
            (MODEL, settings(10**100), UnsupportedGenerationLimit),
            (MODEL, TextGenerationSettings(response_mode="raw"), ValueError),
            (MODEL, "private", TypeError),
        ]
        cases.extend((m, settings(n), UnsupportedGenerationLimit)
                     for m in (*OLD, "unknown") for n in (1000, 8192))
        with patch.object(factory, "_load_engine_class") as load, patch.dict(
            sys.modules, {"config.secrets": None, "openai": None}
        ):
            for model, value, error in cases:
                for args, build in (((), GrokEngine), (("xai",), factory.create_llm)):
                    with self.subTest(model=model, build=build), self.assertRaises(error) as exc:
                        build(*args, "private", model, settings=value)
                    self.assertNotIn("private", str(exc.exception))
            load.assert_not_called()
        self.client.assert_not_called()

    @patch.dict(registry.LLM_CATALOG, grok_fast={"provider": "xai", "model": OLD[0]})
    def test_facade_preflight(self):
        with patch.object(factory, "_load_engine_class") as load:
            for provider, model, limit in (
                ("grok", MODEL, 128001), ("xai", "private", 1000),
                ("grok", None, 8192), (None, None, 8192),
            ):
                with self.assertRaises(facade.FacadeProviderError) as exc:
                    session(provider, model, max_output_tokens=limit)
                self.assertNotIn("private", str(exc.exception))
            load.assert_not_called()
        self.client.assert_not_called()

    def test_default_route_without_limit(self):
        self.assertEqual(session(model=None)._llm.model_name, MODEL)
        with patch.object(factory, "create_llm") as build:
            session(None, None)
            self.assertEqual(build.call_args_list, [
                call(provider="google", system_instruction="system", model=GEMINI),
                call(provider="xai", system_instruction="system", model=MODEL, reasoning_effort="none"),
            ])

    def test_legacy_calls(self):
        for model in (*OLD, "unknown", MODEL):
            for engine in (GrokEngine("sys", model), factory.create_llm("xai", "sys", model)):
                self.assertEqual((engine.provider_name, engine.model_name), ("xai", model))
                self.assertEqual(list(engine.ask_stream("q")), [("reply", [])])
                key = "max_completion_tokens" if model == MODEL else "max_tokens"
                self.assertEqual(engine.client.requests, [{
                    "model": model, "messages": engine.history[:2], "stream": True,
                    "temperature": LLM_TEMPERATURE, key: 1000,
                }])
        with self.assertRaises(TypeError):
            GrokEngine("sys", MODEL, settings(1))

    def test_missing_key(self):
        self.key.XAI_API_KEY = ""
        for model in (OLD[0], MODEL):
            with self.assertRaisesRegex(EnvironmentError, r"^XAI_API_KEY is not defined\.$"):
                GrokEngine("sys", model)
        self.client.assert_not_called()

    def test_direct_model_ignores_catalog_order(self):
        roles = [("grok_fast", "none"), ("grok_reasoning", "low")]
        for order in (roles, roles[::-1]):
            catalog = {k: dict(provider="xai", model=MODEL, reasoning_effort=v) for k, v in order}
            with patch.object(registry, "LLM_CATALOG", catalog):
                chat = session(max_output_tokens=8192)
                chat.ask("q")
                self.assertNotIn("reasoning_effort", chat._llm.client.requests[0])

    def test_split_emotion_and_history(self):
        engine = GrokEngine("sys", MODEL)
        engine.client.parts = ["Hi", None, "[hap", "py] there"]
        self.assertEqual(list(engine.ask_stream("q")), [("Hi", []), (" there", ["happy"])])
        list(engine.ask_stream("next"))
        self.assertEqual(engine.client.requests[1]["messages"], [
            {"role": "system", "content": "sys"}, {"role": "user", "content": "q"},
            {"role": "assistant", "content": "Hi[happy] there"},
            {"role": "user", "content": "next"},
        ])

    def test_isolation_and_reset(self):
        chats = [session(), session(max_output_tokens=8192)]
        for chat in chats * 2:
            chat.ask("turn")
        chats[1]._llm.reset_session()
        self.assertEqual(chats[1]._llm.history, [{"role": "system", "content": "system"}])
        barrier = Barrier(2)
        for chat in chats:
            chat._llm.client.barrier = barrier
        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(list(pool.map(lambda c: c.ask("parallel"), chats)), ["reply"] * 2)
        for chat, limit, length in zip(chats, (1000, 8192), (6, 2)):
            requests = chat._llm.client.requests
            self.assertEqual([r["max_completion_tokens"] for r in requests], [limit] * 3)
            self.assertEqual([len(r["messages"]) for r in requests], [2, 4, length])

    def test_sdk_failure(self):
        chat = session(max_output_tokens=8192)
        client = chat._llm.client
        client.failure = TypeError("fake-xai-key private-prompt sdk-detail")
        with self.assertRaisesRegex(RuntimeError, "^xai failed: text generation failed$"):
            chat.ask("private-prompt")
        self.assertEqual(len(client.requests), 1)
        self.assertEqual(client.requests[0]["max_completion_tokens"], 8192)
        self.assertNotIn("max_tokens", client.requests[0])
        self.client.assert_called_once()

    def test_client_failure(self):
        for error in (ValueError, ImportError, OSError, TypeError, RuntimeError):
            for limit in (None, 8192):
                self.client.reset_mock()
                self.client.side_effect = error("fake-xai-key sdk-detail")
                expected = facade.FacadeProviderError if limit or error is ValueError else error
                with self.assertRaises(expected) as exc:
                    session(max_output_tokens=limit)
                self.assertNotIn("fake-xai-key", str(exc.exception))
                self.assertNotIn("sdk-detail", str(exc.exception))
                self.client.assert_called_once()

    def test_clean_imports(self):
        code = """
import sys
import llm.factory
import llm.grok_engine
import framework
assert len(framework.__all__) == 127
for name in ("openai", "config.secrets", "dotenv", "google.genai", "xai_sdk"):
    assert name not in sys.modules, name
"""
        subprocess.run([sys.executable, "-B", "-c", code],
                       cwd=Path(__file__).resolve().parents[1], check=True)
