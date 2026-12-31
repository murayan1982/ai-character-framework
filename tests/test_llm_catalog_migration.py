import inspect
import subprocess
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from dataclasses import fields
from pathlib import Path
from threading import Barrier
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch

import framework
from framework import facade
from framework.text_generation_settings import TextGenerationSettings
from llm import builder, factory
from llm.grok_engine import GrokEngine
from registry import llm as registry
from tests.test_default_route_generation_settings import GoogleClient, XaiClient
from tests.test_openai_generation_settings import FakeClient


LUNA = "gpt-6-luna"
GEMINI = "gemini-3.1-flash-lite"
GROK = "grok-4.3"
create = framework.create_text_chat_session


class CatalogMigrationTests(unittest.TestCase):
    def setUp(self):
        self.addCleanup(self.assertEqual, registry.LLM_CATALOG, deepcopy(registry.LLM_CATALOG))
        self.google = Mock(side_effect=GoogleClient)
        self.openai = Mock(side_effect=lambda **kw: XaiClient(**kw) if "base_url" in kw
                           else FakeClient(**kw))
        sdk = NS(Client=self.google)
        config = NS(app_preset="text_chat", character_name="demo",
                    input_language_code="ja", output_language_code="en")
        for scope in (
            patch.dict(sys.modules, {
                "google": NS(genai=sdk), "google.genai": sdk, "openai": NS(OpenAI=self.openai),
                "config.secrets": NS(GOOGLE_API_KEY="fake", XAI_API_KEY="fake", OPENAI_API_KEY="fake",
                                     ELEVENLABS_API_KEY="fake"),
            }),
            patch.object(facade, "_load_facade_config", return_value=config),
            patch.object(facade, "_build_system_instruction", return_value="system"),
        ):
            scope.start()
            self.addCleanup(scope.stop)

    def test_registry(self):
        self.assertEqual(registry.LLM_CATALOG, {
            "openai_fast": dict(provider="openai", model=LUNA),
            "gemini_fast": dict(provider="google", model=GEMINI),
            "grok_fast": dict(provider="xai", model=GROK, reasoning_effort="none"),
            "grok_reasoning": dict(provider="xai", model=GROK, reasoning_effort="low"),
        })
        self.assertEqual(registry.LLM_ROUTES, {
            "chat": dict(primary="gemini_fast", fallback="grok_fast"),
            "code": dict(primary="grok_fast", fallback="gemini_fast"),
        })
        builder.validate_llm_registry()
        self.google.assert_not_called()
        self.openai.assert_not_called()

    def test_openai(self):
        for options, n in (({}, 1000), ({"max_output_tokens": 8192}, 8192)):
            chat = create(provider="openai", **options)
            self.assertEqual(chat.info.model, LUNA)
            chat.ask("q")
            self.assertEqual(chat._llm.client.requests, [dict(
                model=LUNA, messages=chat._llm.history[:2], stream=True,
                reasoning_effort="none", max_completion_tokens=n,
            )])
        for model in ("gpt-4o-mini", "unknown"):
            chat = create(None, None, "openai", model)
            chat.ask("q")
            request, = chat._llm.client.requests
            self.assertEqual((request["model"], request["max_tokens"]), (model, 1000))
            self.assertNotIn("reasoning_effort", request)

    def test_google(self):
        for provider in ("google", "gemini"):
            for options, n in (({}, 1000), ({"max_output_tokens": 8192}, 8192),
                               ({"max_output_tokens": 65536}, 65536)):
                chat = create(provider=provider, **options)
                self.assertEqual((chat.info.provider, chat.info.model), ("google", GEMINI))
                chat.reset()
                for _ in range(11):
                    chat.ask("q")
                self.assertEqual(chat._llm.client.configs, [(GEMINI, dict(
                    system_instruction="system", temperature=0.7, max_output_tokens=n,
                ))] * 3)
        preview = GEMINI + "-preview"
        chat = create(provider="google", model=preview, max_output_tokens=65536)
        self.assertEqual(chat._llm.client.configs[0][0], preview)

    def check_grok(self, request, n, effort):
        self.assertEqual((request["model"], request["max_completion_tokens"]), (GROK, n))
        self.assertTrue({"max_tokens", "max_output_tokens"}.isdisjoint(request))
        if effort is None:
            self.assertNotIn("reasoning_effort", request)
        else:
            self.assertEqual(request["reasoning_effort"], effort)

    def test_grok_order_and_direct_override(self):
        reverse = dict(reversed(list(registry.LLM_CATALOG.items())))
        with patch.object(registry, "LLM_CATALOG", reverse):
            for alias in ("xai", "grok"):
                for model, effort in ((None, "none"), (GROK, None)):
                    chat = create(provider=alias, model=model)
                    self.assertEqual((chat.info.provider, chat.info.model), ("xai", GROK))
                    chat.ask("q")
                    self.check_grok(chat._llm.client.requests[0], 1000, effort)

    def test_production_chat(self):
        for opts in ({}, {"max_output_tokens": None}, {"max_output_tokens": 1000},
                     {"max_output_tokens": 8192}, {"max_output_tokens": 65536}):
            n = opts.get("max_output_tokens") or 1000
            chat = create(**opts)
            g, x = chat._llm.primary.client, chat._llm.fallback.client
            self.assertEqual(g.configs[0][0], GEMINI)
            self.assertEqual(g.configs[0][1]["max_output_tokens"], n)
            self.assertEqual(chat.ask("first"), "primary")
            self.assertEqual(x.requests, [])
            g.fail = True
            self.assertEqual(chat.ask("second"), "fallback")
            request, = x.requests
            self.check_grok(request, n, "none")
        self.assertEqual(create(model="ignored").info.route_name, "chat")

    def test_preflight_limits(self):
        with patch.object(factory, "_load_engine_class", wraps=factory._load_engine_class) as load:
            for provider in (None, "gemini", "google"):
                for n in (65537, 128000):
                    with self.assertRaises(facade.FacadeProviderError):
                        create(provider=provider, max_output_tokens=n)
            load.assert_not_called()
        self.google.assert_not_called()
        self.openai.assert_not_called()

    def test_builder_routes(self):
        router = builder.build_llm("system")
        chat, code = router.chat_llm, router.code_llm
        self.assertEqual((chat.model_name, code.model_name), (GEMINI+"->"+GROK, GROK+"->"+GEMINI))
        chat.primary.client.fail = True
        self.assertEqual(list(router.ask_stream("hello")), [("fallback", [])])
        self.assertEqual(list(router.ask_stream("python")), [("fallback", [])])
        for engine in (chat.fallback, code.primary):
            request, = engine.client.requests
            self.check_grok(request, 1000, "none")
        code.primary.client.fail = True
        self.assertEqual(list(router.ask_stream("python")), [("primary", [])])
        low = builder._build_single_llm("grok_reasoning", "system")
        list(low.ask_stream("q"))
        self.check_grok(low.client.requests[0], 1000, "low")

    def test_invalid_catalog_before_clients(self):
        for key, change in (
            ("grok_fast", {"reasoning_effort": "high"}),
            ("grok_fast", {"reasoning_effort": "low"}),
            ("grok_fast", {"model": "grok-4-fast-non-reasoning"}),
            ("grok_fast", {"provider": "google"}),
            ("gemini_fast", {"reasoning_effort": "none"}),
            ("openai_fast", {"reasoning_effort": "low"}),
            ("openai_fast", {"provider": "google"}),
            ("grok_fast", None), ("openai_fast", None), ("gemini_fast", None),
        ):
            with self.subTest(key=key, change=change), patch.dict(registry.LLM_CATALOG):
                entry = registry.LLM_CATALOG.pop(key)
                if change is not None:
                    registry.LLM_CATALOG[key] = {**entry, **change}
                with self.assertRaises(ValueError):
                    builder.validate_llm_registry()
                with self.assertRaises(facade.FacadeProviderError):
                    create(provider=entry["provider"])
                if key != "openai_fast":
                    with self.assertRaises(facade.FacadeProviderError):
                        create()
        self.google.assert_not_called()
        self.openai.assert_not_called()

    def check_invalid_default(self, provider):
        aliases = {"xai": "grok", "google": "gemini"}
        with patch.object(factory, "_load_engine_class", wraps=factory._load_engine_class) as load, \
                patch.object(builder, "create_llm", wraps=builder.create_llm) as build:
            with self.subTest(path="validate"), self.assertRaises(ValueError):
                builder.validate_llm_registry()
            with self.subTest(path="builder"), self.assertRaises(ValueError):
                builder.build_llm("system")
            for name in (provider, aliases.get(provider)):
                if name:
                    with self.subTest(path=name):
                        with self.assertRaises(facade.FacadeProviderError) as caught:
                            create(provider=name)
                        self.assertNotIn("private", str(caught.exception))
            build.assert_not_called()
            load.assert_not_called()
            self.google.assert_not_called()
            self.openai.assert_not_called()

    def test_wrong_default_provider_or_role(self):
        for provider, key in (
            ("xai", "openai_fast"), ("xai", "gemini_fast"), ("xai", "grok_reasoning"),
            ("google", "openai_fast"), ("google", "grok_fast"),
            ("openai", "gemini_fast"), ("openai", "grok_fast"),
        ):
            with self.subTest(provider=provider, key=key), patch.dict(
                registry.DEFAULT_LLM_KEYS, {provider: key}
            ):
                self.check_invalid_default(provider)

    def test_missing_and_invalid_defaults(self):
        defaults = registry.DEFAULT_LLM_KEYS
        self.assertEqual(defaults, dict(google="gemini_fast", xai="grok_fast", openai="openai_fast"))
        for provider in ("google", "xai", "openai"):
            with self.subTest(missing=provider), patch.dict(defaults):
                del defaults[provider]
                self.check_invalid_default(provider)
            for key in ("private-missing", None, "", 1, []):
                with self.subTest(provider=provider, key=key), patch.dict(defaults, {provider: key}):
                    self.check_invalid_default(provider)

    def test_catalog_provider_mismatch(self):
        for provider, key in registry.DEFAULT_LLM_KEYS.items():
            other = "google" if provider != "google" else "openai"
            entry = dict(provider=other, model="private-model")
            with self.subTest(key=key), patch.dict(registry.LLM_CATALOG, {key: entry}):
                self.check_invalid_default(provider)
        with patch.dict(registry.LLM_CATALOG, grok_reasoning=dict(provider="google", model=GEMINI)):
            with self.assertRaises(ValueError):
                builder.validate_llm_registry()

    def test_direct_override_ignores_bad_defaults(self):
        with patch.dict(registry.DEFAULT_LLM_KEYS, xai="openai_fast", google="grok_fast"):
            for model in (GROK, "grok-4-fast-non-reasoning"):
                chat = create(provider="grok", model=model)
                self.assertEqual((chat.info.provider, chat.info.model), ("xai", model))
                chat.ask("q")
                request, = chat._llm.client.requests
                self.assertEqual(request["model"], model)
                self.assertNotIn("reasoning_effort", request)
                key = "max_completion_tokens" if model == GROK else "max_tokens"
                self.assertEqual(request[key], 1000)
            self.google.assert_not_called()
        with patch.dict(registry.LLM_CATALOG, custom=dict(provider="google", model="custom")):
            builder.validate_llm_registry()

    def test_internal_guards(self):
        for provider, model, effort in (("google", GEMINI, "none"), ("openai", LUNA, "low"),
                                        ("xai", "old", "none"), ("xai", GROK, True)):
            with self.assertRaises(ValueError):
                factory.create_llm(provider, "system", model, reasoning_effort=effort)
        with self.assertRaises(ValueError):
            GrokEngine("system", GROK, reasoning_effort="invalid")
        self.google.assert_not_called()
        self.openai.assert_not_called()

    def test_parallel_roles(self):
        engines = [
            create(provider="grok", max_output_tokens=8192)._llm,
            factory.create_llm("xai", "system", GROK, reasoning_effort="low",
                               settings=TextGenerationSettings(max_output_tokens=65536)),
            GrokEngine("system", GROK),
        ]
        barrier = Barrier(3)

        def send(engine):
            barrier.wait(timeout=5)
            return list(engine.ask_stream("parallel"))

        for engine in engines * 2:
            list(engine.ask_stream("turn"))
        for engine in engines:
            engine.reset_session()
        with ThreadPoolExecutor(3) as pool:
            self.assertEqual(list(pool.map(send, engines, timeout=10)), [[("fallback", [])]] * 3)
        for engine, n, effort in zip(engines, (8192, 65536, 1000), ("none", "low", None)):
            self.assertEqual(len(engine.client.requests), 3)
            for request in engine.client.requests:
                self.check_grok(request, n, effort)
            self.assertEqual(len(engine.client.requests[-1]["messages"]), 2)

    def test_public_contract_and_lazy_validation(self):
        self.assertEqual(len(framework.__all__), 127)
        self.assertEqual(tuple(inspect.signature(create).parameters), (
            "preset", "character_name", "provider", "model", "project_root",
            "max_output_tokens", "response_mode", "structured_output",
        ))
        self.assertEqual(tuple(f.name for f in fields(facade.TextChatSessionInfo)), (
            "preset", "character_name", "input_language_code", "output_language_code",
            "llm_mode", "provider", "model", "route_name", "api_version", "session_type",
            "supports_streaming", "supports_reset", "supports_interrupt", "supports_events",
            "supports_close", "supports_voice_input", "supports_voice_output", "supports_live2d",
        ))
        code = """
import sys
from llm.builder import validate_llm_registry
validate_llm_registry()
for name in ("llm.router_llm", "config.settings", "config.secrets", "dotenv",
             "openai", "google.genai", "xai_sdk"):
    assert name not in sys.modules, name
"""
        subprocess.run([sys.executable, "-B", "-c", code],
                       cwd=Path(__file__).resolve().parents[1], check=True)
