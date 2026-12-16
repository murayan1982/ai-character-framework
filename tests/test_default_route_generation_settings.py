import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from threading import Barrier
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch

import framework
from framework import facade
from llm import factory
from llm.fallback_llm import FallbackLLM
from llm.gemini_engine import GeminiEngine
from llm.grok_engine import GrokEngine
from registry import llm as registry


GEMINI = "gemini-3.1-flash-lite"
GROK = "grok-4.3"
OLD = "grok-4-fast-non-reasoning"


class GoogleClient:
    def __init__(self, *, api_key):
        self.chats = self
        self.configs = []
        self.streams = []
        self.summaries = []
        self.fail = False
        self.barrier = None

    def create(self, *, model, config):
        self.configs.append(deepcopy((model, config)))
        chat_id = len(self.configs)
        return NS(send_message_stream=lambda text: self.stream(chat_id, text),
                  send_message=lambda prompt: self.summary(chat_id, prompt))

    def stream(self, chat_id, text):
        self.streams.append((chat_id, text))
        if self.barrier:
            self.barrier.wait(timeout=5)
        if self.fail:
            raise RuntimeError("primary unavailable")
        return [NS(text="primary")]

    def summary(self, chat_id, prompt):
        self.summaries.append((chat_id, prompt))
        return NS(text="Friendly")


class XaiClient:
    def __init__(self, *, api_key, base_url):
        self.chat = NS(completions=self)
        self.requests = []
        self.fail = False

    def create(self, **kwargs):
        self.requests.append(deepcopy(kwargs))
        if self.fail:
            raise RuntimeError("fake-xai private-input sdk-detail")
        return [NS(choices=[NS(delta=NS(content="fallback"))])]


def catalog(primary=GEMINI, fallback=GROK):
    entries = deepcopy(registry.LLM_CATALOG)
    entries["gemini_fast"]["model"] = primary
    entries["grok_fast"]["model"] = fallback
    if fallback != GROK:
        entries["grok_fast"].pop("reasoning_effort", None)
    return patch.object(registry, "LLM_CATALOG", entries)


create = framework.create_text_chat_session


class DefaultRouteTests(unittest.TestCase):
    def setUp(self):
        for data in (registry.LLM_CATALOG, registry.LLM_ROUTES):
            self.addCleanup(self.assertEqual, data, deepcopy(data))
        self.google = Mock(side_effect=GoogleClient)
        self.xai = Mock(side_effect=XaiClient)
        sdk = NS(Client=self.google)
        config = NS(app_preset="text_chat", character_name="demo",
                    input_language_code="ja", output_language_code="en")
        for scope in (
            patch.dict(sys.modules, {
                "google": NS(genai=sdk), "google.genai": sdk,
                "openai": NS(OpenAI=self.xai),
                "config.secrets": NS(GOOGLE_API_KEY="fake-google", XAI_API_KEY="fake-xai"),
            }),
            patch.object(facade, "_load_facade_config", return_value=config),
            patch.object(facade, "_build_system_instruction", return_value="private-system"),
        ):
            scope.start()
            self.addCleanup(scope.stop)

    def clients(self, session):
        self.assertEqual(session.info, facade.TextChatSessionInfo(
            "text_chat", "demo", "ja", "en", "default_route", None, None, "chat"
        ))
        self.assertEqual(session._settings.response_mode, "character")
        route = session._llm
        self.assertIsInstance(route, FallbackLLM)
        self.assertIsInstance(route.primary, GeminiEngine)
        self.assertIsInstance(route.fallback, GrokEngine)
        return route.primary.client, route.fallback.client

    def check_limits(self, google, xai, limit, chats=1, sends=1):
        self.assertEqual([(m, c["max_output_tokens"]) for m, c in google.configs],
                         [(GEMINI, limit)] * chats)
        self.assertEqual([(r["model"], r["max_completion_tokens"]) for r in xai.requests],
                         [(GROK, limit)] * sends)
        for r in xai.requests:
            self.assertTrue({"max_tokens", "max_output_tokens"}.isdisjoint(r))

    def test_route_limits_at_sdk_boundaries(self):
        cases = [{}, {"max_output_tokens": None}]
        cases.extend({"max_output_tokens": n} for n in (1, 1000, 8192, 65535, 65536))
        with catalog():
            for options in cases:
                with self.subTest(options=options):
                    chat = create(**options)
                    value = options.get("max_output_tokens")
                    self.assertIs(chat._settings.max_output_tokens_explicit, value is not None)
                    g, x = self.clients(chat)
                    g.fail = True
                    self.assertEqual(chat.ask("question"), "fallback")
                    self.assertEqual(g.streams, [(1, "question")])
                    self.assertEqual(g.summaries, [])
                    self.check_limits(g, x, value if value is not None else 1000)
                    self.assertEqual(x.requests[0]["messages"][-1]["content"], "question")
        self.assertEqual((self.google.call_count, self.xai.call_count), (7, 7))

    def reject(self, error=facade.FacadeProviderError, **options):
        with patch.object(factory, "_load_engine_class", wraps=factory._load_engine_class) as load, \
                patch.object(factory, "create_llm", wraps=factory.create_llm) as build:
            with self.assertRaises(error) as caught:
                create(**options)
            message = ("Invalid text generation settings" if error is facade.FacadeConfigError
                       else "Unsupported text generation settings")
            self.assertEqual(str(caught.exception), message)
            load.assert_not_called()
            build.assert_not_called()
            self.google.assert_not_called()
            self.xai.assert_not_called()

    def test_unsupported_candidates(self):
        for primary, fallback in (("unknown", GROK), (GEMINI, OLD), ("unknown", "other")):
            with self.subTest(pair=(primary, fallback)), catalog(primary, fallback):
                self.reject(max_output_tokens=8192)

    def test_preflight(self):
        with catalog():
            for n in (65537, 128000, 128001, 10**100):
                with self.subTest(limit=n):
                    self.reject(max_output_tokens=n)
            self.reject(response_mode="raw")
            for n in (0, -1, True, False, "8192", 8192.0):
                with self.subTest(invalid=n):
                    self.reject(facade.FacadeConfigError, max_output_tokens=n)

    def test_primary_success(self):
        with catalog():
            chat = create(max_output_tokens=8192)
            g, x = self.clients(chat)
            self.assertEqual(chat.ask("question"), "primary")
            self.assertEqual(g.streams, [(1, "question")])
            self.assertEqual(g.summaries, [])
            self.check_limits(g, x, 8192, sends=0)

    def test_both_fail_once(self):
        with catalog():
            chat = create(max_output_tokens=8192)
            g, x = self.clients(chat)
            g.fail = x.fail = True
            with self.assertRaisesRegex(RuntimeError, "^xai failed: text generation failed$"):
                chat.ask("private-input")
            self.assertEqual(g.streams, [(1, "private-input")])
            self.assertEqual(g.summaries, [])
            self.check_limits(g, x, 8192)
            self.google.assert_called_once()
            self.xai.assert_called_once()

    def test_direct_failure_does_not_switch(self):
        for provider, model in (("gemini", GEMINI), ("grok", GROK)):
            self.google.reset_mock()
            self.xai.reset_mock()
            chat = create(provider=provider, model=model, max_output_tokens=8192)
            client = chat._llm.client
            client.fail = True
            with self.assertRaises(RuntimeError):
                chat.ask("direct")
            counts = self.google.call_count, self.xai.call_count
            if provider == "gemini":
                self.assertEqual(counts, (1, 0))
                self.assertEqual(client.streams, [(1, "direct")])
            else:
                self.assertEqual(counts, (0, 1))
                self.assertEqual(len(client.requests), 1)

    def test_public_reset(self):
        with catalog():
            chat = create(max_output_tokens=8192)
            g, x = self.clients(chat)
            self.assertEqual(chat.ask("first"), "primary")
            g.fail = True
            self.assertEqual(chat.ask("before"), "fallback")
            chat.reset()
            self.assertEqual(chat.ask("after"), "fallback")
            self.check_limits(g, x, 8192, chats=2, sends=2)
            self.assertEqual(g.streams, [(1, "first"), (1, "before"), (2, "after")])
            for request, text in zip(x.requests, ("before", "after")):
                self.assertEqual(request["messages"], [
                    {"role": "system", "content": "private-system"},
                    {"role": "user", "content": text},
                ])

    def test_mood_refresh_then_fallback(self):
        with catalog():
            chat = create(max_output_tokens=8192)
            g, x = self.clients(chat)
            for _ in range(10):
                self.assertEqual(chat.ask("turn"), "primary")
            self.assertEqual(g.summaries, [])
            g.fail = True
            self.assertEqual(chat.ask("eleven"), "fallback")
            self.assertEqual([i for i, _ in g.summaries], [1])
            self.assertEqual([i for i, _ in g.streams], [1] * 10 + [2])
            self.assertIn("Friendly", g.streams[-1][1])
            self.check_limits(g, x, 8192, chats=2)
            self.assertEqual(x.requests[0]["messages"][-1]["content"], "eleven")

    def test_parallel_isolation(self):
        with catalog():
            chats = [create(), create(max_output_tokens=8192), create(max_output_tokens=65536)]
            clients = [self.clients(c) for c in chats]
            for _ in range(2):
                for c, text in zip(chats, "ABC"):
                    self.assertEqual(c.ask(text), "primary")
            chats[1].reset()
            clients[1][0].fail = True
            barrier = Barrier(3)
            for g, x in clients:
                g.barrier = barrier
            with ThreadPoolExecutor(3) as pool:
                futures = [pool.submit(c.ask, t) for c, t in zip(chats, "ABC")]
                self.assertEqual([f.result(timeout=10) for f in futures],
                                 ["primary", "fallback", "primary"])
            self.assertFalse(barrier.broken)
            for (g, x), text, n in zip(clients, "ABC", (1000, 8192, 65536)):
                reset = text == "B"
                self.check_limits(g, x, n, chats=2 if reset else 1, sends=int(reset))
                self.assertEqual(g.streams, [(1, text), (1, text), (2 if reset else 1, text)])
            self.assertEqual(clients[1][1].requests[0]["messages"][-1]["content"], "B")
            for (g, x), chat, text, n in zip(clients, chats, "ABC", (1000, 8192, 65536)):
                g.barrier = None
                g.fail = True
                self.assertEqual(chat.ask(text), "fallback")
                self.assertEqual(x.requests[-1]["max_completion_tokens"], n)
                users = [m["content"] for m in x.requests[-1]["messages"] if m["role"] == "user"]
                self.assertEqual(users, [text] * (2 if text == "B" else 1))

    @catalog(fallback=OLD)
    def test_legacy_catalog_defaults(self):
        for options in ({}, {"max_output_tokens": None}):
            chat = create(**options)
            g, x = self.clients(chat)
            self.assertEqual(chat.ask("first"), "primary")
            g.fail = True
            self.assertEqual(chat.ask("second"), "fallback")
            self.assertEqual(g.configs[0][0], GEMINI)
            self.assertEqual(g.configs[0][1]["max_output_tokens"], 1000)
            self.assertEqual(len(x.requests), 1)
            self.assertEqual(x.requests[0]["model"], OLD)
            self.assertEqual(x.requests[0]["max_tokens"], 1000)
            self.assertNotIn("max_completion_tokens", x.requests[0])

    @catalog(fallback=OLD)
    def test_legacy_catalog_rejects_explicit_limits(self):
        for limit in (1000, 8192):
            self.reject(max_output_tokens=limit)
