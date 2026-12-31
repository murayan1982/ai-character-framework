import inspect
import subprocess
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from config import calibration
from framework import create_text_chat_session as create
from framework import facade
from framework.text_generation_settings import TextGenerationSettings
from llm import factory
from registry.llm import LLM_CATALOG, LLM_ROUTES


class GenerationIntegrationTests(unittest.TestCase):
    def setUp(self):
        config = SimpleNamespace(
            app_preset="text_chat", character_name="demo",
            input_language_code="ja", output_language_code="en",
        )
        self.config = self.replace(facade, "_load_facade_config", config)
        self.prompt = self.replace(facade, "_build_system_instruction", "private-prompt")
        self.load = self.replace(factory, "_load_engine_class", SimpleNamespace)
        self.catalog = deepcopy(LLM_CATALOG)
        self.routes = deepcopy(LLM_ROUTES)

    def replace(self, module, name, result):
        change = patch.object(module, name, return_value=result)
        self.addCleanup(change.stop)
        return change.start()

    def enable_fake(self):
        return self.replace(factory, "_generation_capabilities",
                            factory.GenerationCapabilities(65536, True))

    def tearDown(self):
        self.assertEqual(LLM_CATALOG, self.catalog)
        self.assertEqual(LLM_ROUTES, self.routes)
        self.assertEqual(calibration.MAX_TOKENS_NORMAL, 1000)

    def test_signature(self):
        p = inspect.Parameter
        params = inspect.signature(create).parameters
        self.assertEqual(tuple(params), (
            "preset", "character_name", "provider", "model",
            "project_root", "max_output_tokens", "response_mode", "structured_output",
        ))
        self.assertIs(params["structured_output"].kind, p.KEYWORD_ONLY)
        self.assertIsNone(params["structured_output"].default)
        for i, param in enumerate(params.values()):
            self.assertEqual(param.kind, p.POSITIONAL_OR_KEYWORD if i < 4 else p.KEYWORD_ONLY)
            self.assertEqual(param.default, "character" if i == 6 else None)
        for extra in ((8192,), (8192, "raw"), (None, 8192, "raw"), (None, 8192, "character", None)):
            with self.assertRaises(TypeError):
                create("text_chat", "demo", "gemini", "model", *extra)
        self.config.assert_not_called()

    def test_legacy_calls_and_aliases(self):
        def legacy(provider, system_instruction, model):
            return SimpleNamespace(provider=provider, model=model)

        old = {"provider": "xai", "model": "grok-4-fast-non-reasoning"}
        with patch.object(factory, "create_llm", legacy), patch.dict(LLM_CATALOG, grok_fast=old):
            for alias, provider in (("gemini", "google"), ("grok", "xai")):
                session = create("text_chat", "demo", alias, "old", project_root="root")
                self.config.assert_called_with(
                    preset="text_chat", character_name="demo", project_root="root"
                )
                self.assertEqual((session._llm.provider, session.info.model), (provider, "old"))
                old = facade.TextChatSession(session._llm, session.info)
                self.assertEqual(old._settings, TextGenerationSettings())
                self.assertIsNot(old._settings, session._settings)
            for kwargs in ({}, {"max_output_tokens": None}, {"response_mode": "character"}):
                session = create(model="ignored", **kwargs)
                self.assertEqual(session._settings, TextGenerationSettings())
                self.assertEqual(session.info.route_name, "chat")
                self.assertIsNone(session.info.model)
                self.assertEqual(session._llm.primary.model, LLM_CATALOG["gemini_fast"]["model"])
                self.assertEqual(session._llm.fallback.model, LLM_CATALOG["grok_fast"]["model"])

    def test_factory_three_arguments_and_direct_guard(self):
        engine = factory.create_llm("google", "prompt", "model")
        self.assertEqual(vars(engine), {"system_instruction": "prompt", "model": "model"})
        self.load.reset_mock()
        settings = TextGenerationSettings(max_output_tokens=1000)
        with self.assertRaises(TypeError):
            factory.create_llm("google", "prompt", "model", settings)
        with self.assertRaises(ValueError):
            factory.create_llm("google", "prompt", "model", settings=settings)
        self.load.assert_not_called()

    def test_invalid_input_precedes_resources(self):
        class Trap:
            def __repr__(self):
                raise AssertionError("repr called")

        secret = "fake-secret"
        for key, values in (
            ("max_output_tokens", (0, -1, True, False, "8192", 1.5, secret, Trap())),
            ("response_mode", (None, "RAW", " raw ", "", False, secret, Trap())),
        ):
            for value in values:
                with self.assertRaises(facade.FacadeConfigError) as caught:
                    create(**{key: value})
                self.assertNotIn(secret, str(caught.exception))
        self.config.assert_not_called()
        self.prompt.assert_not_called()
        self.load.assert_not_called()

    @patch.dict(LLM_CATALOG, grok_fast={"provider": "xai", "model": "grok-4-fast-non-reasoning"})
    def test_production_rejects_extensions_before_loading(self):
        for provider in (None, "openai", "gemini", "grok"):
            cases = [{"response_mode": "raw"}]
            if provider == "gemini":
                cases.extend([{"max_output_tokens": 65537},
                              {"model": "unknown", "max_output_tokens": 1000}])
            else:
                old = {"model": "gpt-4o-mini"} if provider == "openai" else {}
                cases.extend(dict(old, max_output_tokens=n) for n in (1000, 8192))
            for kwargs in cases:
                with self.assertRaises(facade.FacadeProviderError) as caught:
                    create(provider=provider, **kwargs)
                for value in ("1000", "8192", "65537", "unknown", "raw", "private-prompt"):
                    self.assertNotIn(value, str(caught.exception))
        self.load.assert_not_called()

    def test_direct_settings(self):
        self.enable_fake()
        for limit, mode in ((1000, "character"), (8192, "raw"), (None, "raw")):
            session = create(provider="openai", model="old", max_output_tokens=limit,
                             response_mode=mode)
            self.assertEqual(session._llm.model, "old")
            self.assertIs(session._llm.settings, session._settings)
            self.assertEqual(session._settings.max_output_tokens, limit or 1000)
            self.assertIs(session._settings.max_output_tokens_explicit, limit is not None)
            self.assertEqual(session._settings.response_mode, mode)

    def test_route_checks_fallback_before_loading_primary(self):
        capabilities = self.enable_fake()
        capabilities.side_effect = lambda provider, model: factory.GenerationCapabilities(
            65536 if provider == "xai" else 128000, provider != "xai"
        )
        for kwargs in ({"response_mode": "raw"}, {"max_output_tokens": 65537}):
            with self.assertRaises(facade.FacadeProviderError):
                create(**kwargs)
        self.load.assert_not_called()
        session = create(max_output_tokens=65536)
        self.assertIs(session._llm.primary.settings, session._settings)
        self.assertIs(session._llm.fallback.settings, session._settings)
        self.assertEqual(session._settings.max_output_tokens, 65536)
        self.assertEqual(self.load.call_count, 2)

    def test_no_retry_or_error_disclosure(self):
        self.enable_fake()
        engine = Mock(side_effect=TypeError("private-prompt fake-secret"))
        self.load.return_value = engine
        with self.assertRaises(facade.FacadeProviderError) as caught:
            create(max_output_tokens=8192)
        self.assertNotIn("private-prompt", str(caught.exception))
        self.assertNotIn("fake-secret", str(caught.exception))
        engine.assert_called_once()
        self.assertEqual(engine.call_args.kwargs["settings"].max_output_tokens, 8192)
        self.load.assert_called_once()

    def _check_legacy_errors(self, provider, expected_loads):
        for options in ({}, {"max_output_tokens": None, "response_mode": "character"}):
            for kind in (ValueError, ImportError, OSError, TypeError, RuntimeError):
                with self.subTest(options=options, kind=kind):
                    error = kind("fake-secret")
                    self.load.reset_mock()
                    engine = Mock(side_effect=[object()] * (len(expected_loads) - 1) + [error])
                    self.load.return_value = engine
                    expected = facade.FacadeProviderError if kind is ValueError else kind
                    with self.assertRaises(expected) as caught:
                        create(provider=provider, **options)
                    if kind is ValueError:
                        self.assertNotIn("fake-secret", str(caught.exception))
                    else:
                        self.assertIs(caught.exception, error)
                    self.assertEqual([c.args[0] for c in self.load.call_args_list], expected_loads)
                    self.assertEqual(engine.call_count, len(expected_loads))
                    for call in engine.call_args_list:
                        self.assertNotIn("settings", call.kwargs)

    def test_legacy_direct_errors(self):
        self._check_legacy_errors("openai", ["openai"])

    def test_legacy_primary_errors(self):
        self._check_legacy_errors(None, ["google"])

    def test_legacy_fallback_errors(self):
        self._check_legacy_errors(None, ["google", "xai"])

    def test_extended_errors_are_sanitized_without_retry(self):
        self.enable_fake()
        for options in ({"max_output_tokens": 1000}, {"response_mode": "raw"}):
            for kind in (ValueError, ImportError, OSError, TypeError, RuntimeError):
                with self.subTest(options=options, kind=kind):
                    self.load.reset_mock()
                    engine = Mock(side_effect=kind("private-prompt fake-secret"))
                    self.load.return_value = engine
                    with self.assertRaises(facade.FacadeProviderError) as caught:
                        create(provider="openai", **options)
                    self.assertNotIn("fake-secret", str(caught.exception))
                    self.assertNotIn("private-prompt", str(caught.exception))
                    self.load.assert_called_once_with("openai")
                    engine.assert_called_once()
                    self.assertEqual(engine.call_args.kwargs["settings"],
                                     TextGenerationSettings(**options))

    def test_concurrent_session_isolation(self):
        self.enable_fake()
        limits = [1000, 8192] * 8
        with ThreadPoolExecutor(max_workers=4) as pool:
            sessions = list(pool.map(lambda n: create(max_output_tokens=n), limits))
        self.assertEqual(len({id(s._settings) for s in sessions}), len(limits))
        for session, limit in zip(sessions, limits):
            self.assertEqual(session._settings.max_output_tokens, limit)
            self.assertIs(session._llm.primary.settings, session._settings)
            self.assertIs(session._llm.fallback.settings, session._settings)

    def test_lazy_import_and_exports(self):
        code = """
import sys
import llm.factory
assert "framework" not in sys.modules
import framework
assert len(framework.__all__) == 127
for name in ("openai", "google.genai", "xai_sdk", "elevenlabs", "pyvts", "config.secrets", "dotenv"):
    assert name not in sys.modules, name
"""
        subprocess.run([sys.executable, "-B", "-c", code],
                       cwd=Path(__file__).resolve().parents[1], check=True)
