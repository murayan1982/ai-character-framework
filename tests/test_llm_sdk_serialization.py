"""Run real SDK serialization in disposable, credential-free interpreters."""
import json
import os
import socket
import subprocess
import sys
import unittest
from contextlib import ExitStack
from functools import wraps
from importlib.metadata import version
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch


LUNA = "gpt-6-luna"
FLASH = "gemini-3.1-flash-lite"
GROK = "grok-4.3"
GOOGLE = "generativelanguage.googleapis.com"
FAKE = "fake-offline-only"
LIMITS = (({}, 1000), ({"max_output_tokens": None}, 1000)) + tuple(
    ({"max_output_tokens": n}, n) for n in (1, 1000, 8192)
)


def isolated(test):
    @wraps(test)
    def run(self):
        if __name__ != "__main__" or os.environ.get("FW_OFFLINE_WORKER") != "1":
            env = {k: os.environ[k] for k in ("SystemRoot", "WINDIR") if k in os.environ}
            env.update(PYTHON_DOTENV_DISABLED="1", PYTHONDONTWRITEBYTECODE="1",
                       PYTHONNOUSERSITE="1", FW_OFFLINE_WORKER="1")
            result = subprocess.run(
                [sys.executable, "-B", "-m", "tests.test_llm_sdk_serialization",
                 "Serialization." + test.__name__],
                cwd=Path(__file__).resolve().parents[1], env=env,
                capture_output=True, text=True, timeout=90,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("Ran 1 test in", result.stderr)
            self.assertTrue(result.stderr.rstrip().endswith("OK"))
            return

        blocked = []

        def deny(*args, **kwargs):
            blocked.append(True)
            raise AssertionError("Unexpected network or credential access")

        guards = [(socket.socket, n) for n in ("connect", "connect_ex", "sendto")]
        guards += [(socket, n) for n in ("create_connection", "getaddrinfo", "gethostbyname",
                                         "gethostbyname_ex", "gethostbyaddr", "getnameinfo")]
        originals = [getattr(obj, n) for obj, n in guards]
        with ExitStack() as stack:
            for obj, n in guards:
                stack.enter_context(patch.object(obj, n, deny))
                self.assertIs(getattr(obj, n), deny)
            # Invoke only the replacement with no address or socket.
            with self.assertRaises(AssertionError):
                socket.getaddrinfo()
            blocked.clear()
            restored = self.install(stack, deny)
            test(self)
        self.assertFalse(blocked)
        for obj, name, original in restored:
            self.assertIs(getattr(obj, name), original)
        self.assertEqual(originals, [getattr(obj, n) for obj, n in guards])
        self.assertNotIn("config.secrets", sys.modules)
        self.assertTrue(all(c.is_closed for c in self.clients))
    return run


class Serialization(unittest.TestCase):
    def install(self, stack, deny):
        for name, pin in (("openai", "2.31.0"), ("google-genai", "1.70.0"),
                          ("pydantic", "2.12.5"), ("xai-sdk", "1.11.0")):
            self.assertEqual(version(name), pin)
        self.assertNotIn("config.secrets", sys.modules)
        keys = SimpleNamespace(OPENAI_API_KEY=FAKE, XAI_API_KEY=FAKE, GOOGLE_API_KEY=FAKE)
        stack.enter_context(patch.dict(sys.modules, {"config.secrets": keys}))
        import framework
        from framework import facade
        from llm.builder import validate_llm_registry

        validate_llm_registry()
        self.assertEqual(len(framework.__all__), 127)
        for name in ("dotenv", "openai", "google.genai", "xai_sdk"):
            self.assertNotIn(name, sys.modules)
        self.create = framework.create_text_chat_session
        self.error = facade.FacadeProviderError
        restored = [(facade, n, getattr(facade, n))
                    for n in ("_load_facade_config", "_build_system_instruction")]
        config = SimpleNamespace(app_preset="text_chat", character_name="demo",
                                 input_language_code="ja", output_language_code="en")
        stack.enter_context(patch.object(facade, "_load_facade_config", return_value=config))
        stack.enter_context(patch.object(facade, "_build_system_instruction", return_value="system"))

        import httpx
        import google.auth
        restored.append((google.auth, "default", google.auth.default))
        stack.enter_context(patch.object(google.auth, "default", deny))
        for cls, method in ((httpx.HTTPTransport, "handle_request"),
                            (httpx.AsyncHTTPTransport, "handle_async_request")):
            restored.append((cls, method, getattr(cls, method)))
            stack.enter_context(patch.object(cls, method, deny))
        import openai
        from google import genai

        self.calls = []
        self.clients = []
        self.fail_primary = False
        real_openai, real_google = openai.OpenAI, genai.Client

        def http():
            client = stack.enter_context(httpx.Client(
                transport=httpx.MockTransport(self.respond), trust_env=False))
            self.clients.append(client)
            return client

        def open_client(*, api_key, **options):
            self.assertEqual(api_key, FAKE)
            client = real_openai(api_key=api_key, http_client=http(), max_retries=0, **options)
            stack.callback(client.close)
            return client

        def google_client(*, api_key):
            self.assertEqual(api_key, FAKE)
            async_http = httpx.AsyncClient(transport=httpx.MockTransport(deny), trust_env=False)
            self.clients.append(async_http)
            stack.callback(close_mock, async_http)
            options = genai.types.HttpOptions(
                httpx_client=http(), httpx_async_client=async_http,
                retry_options=genai.types.HttpRetryOptions(attempts=1),
            )
            client = real_google(api_key=api_key, vertexai=False, http_options=options)
            stack.callback(client.close)
            return client

        def close_mock(client):
            # MockTransport closes without I/O. Avoid an event loop's socket pair.
            with self.assertRaises(StopIteration):
                client.aclose().send(None)

        stack.enter_context(patch.object(openai, "OpenAI", open_client))
        stack.enter_context(patch.object(genai, "Client", google_client))
        return restored + [(openai, "OpenAI", real_openai), (genai, "Client", real_google)]

    def respond(self, request):
        import httpx
        url = request.url
        self.calls.append((request.method, url.scheme, url.host, url.path,
                           json.loads(request.content)))
        if url.host == GOOGLE:
            if self.fail_primary:
                return httpx.Response(503, json={"error": {"code": 503, "message": "offline"}})
            event = {"candidates": [{"content": {"role": "model", "parts": [{"text": "reply"}]},
                                     "finishReason": "STOP"}]}
            end = ""
        else:
            event = {"id": "offline", "object": "chat.completion.chunk", "created": 1,
                     "model": self.calls[-1][-1]["model"],
                     "choices": [{"index": 0, "delta": {"content": "reply"}}]}
            end = "data: [DONE]\n\n"
        return httpx.Response(200, headers={"content-type": "text/event-stream"},
                              content="data: " + json.dumps(event) + "\n\n" + end)

    def send(self, **options):
        self.calls.clear()
        chat = self.create(**options)
        self.assertEqual(chat.ask("question"), "reply")
        self.assertEqual(len(self.calls), 1)
        return chat

    def check_chat(self, model, limit, effort=None, legacy=False):
        *route, body = self.calls[-1]
        host = "api.x.ai" if model.startswith("grok") else "api.openai.com"
        self.assertEqual(route, ["POST", "https", host, "/v1/chat/completions"])
        self.assertEqual(body["model"], model)
        self.assertIs(body["stream"], True)
        self.assertEqual(body["messages"], [{"role": "system", "content": "system"},
                                            {"role": "user", "content": "question"}])
        key = "max_tokens" if legacy else "max_completion_tokens"
        self.assertIs(type(body[key]), int)
        self.assertEqual(body[key], limit)
        self.assertNotIn("max_completion_tokens" if legacy else "max_tokens", body)
        self.assertNotIn("max_output_tokens", body)
        if effort is None:
            self.assertNotIn("reasoning_effort", body)
        else:
            self.assertEqual(body["reasoning_effort"], effort)
        if model == LUNA:
            self.assertNotIn("temperature", body)
        else:
            self.assertEqual(body["temperature"], 0.7)

    def check_google(self, limit, model=FLASH):
        *route, body = self.calls[0]
        self.assertEqual(route, ["POST", "https", GOOGLE,
                                 f"/v1beta/models/{model}:streamGenerateContent"])
        config = body["generationConfig"]
        self.assertIs(type(config["maxOutputTokens"]), int)
        self.assertEqual(config["maxOutputTokens"], limit)
        self.assertEqual(config["temperature"], 0.7)
        self.assertEqual(body["systemInstruction"]["parts"], [{"text": "system"}])
        self.assertEqual(body["contents"], [{"role": "user", "parts": [{"text": "question"}]}])
        for field in ("max_tokens", "max_completion_tokens", "max_output_tokens",
                      "reasoning_effort", "maxTokens", "maxCompletionTokens", "reasoningEffort"):
            self.assertNotIn(field, body)
            self.assertNotIn(field, config)

    @isolated
    def test_luna(self):
        for model in ({}, {"model": LUNA}):
            for options, n in LIMITS + (({"max_output_tokens": 128000}, 128000),):
                self.send(provider="openai", **model, **options)
                self.check_chat(LUNA, n, "none")

    @isolated
    def test_gemini(self):
        for provider in ("gemini", "google"):
            for options, n in LIMITS + (({"max_output_tokens": 65536}, 65536),):
                self.send(provider=provider, **options)
                self.check_google(n)
        self.send(provider="google", model=FLASH + "-preview", max_output_tokens=65536)
        self.check_google(65536, FLASH + "-preview")

    @isolated
    def test_reset(self):
        chat = self.send(provider="gemini", max_output_tokens=8192)
        self.check_google(8192)
        self.calls.clear()
        chat.reset()
        self.assertEqual(chat.ask("question"), "reply")
        self.assertEqual(len(self.calls), 1)
        self.check_google(8192)

    @isolated
    def test_grok(self):
        for provider, model in (("grok", {}), ("xai", {}), ("xai", {"model": GROK})):
            for options, n in LIMITS + (({"max_output_tokens": 65536}, 65536),
                                       ({"max_output_tokens": 128000}, 128000)):
                self.send(provider=provider, **model, **options)
                self.check_chat(GROK, n, None if model else "none")

    @isolated
    def test_builder(self):
        from llm.builder import _build_single_llm
        for role, effort in (("grok_fast", "none"), ("grok_reasoning", "low")):
            self.calls.clear()
            engine = _build_single_llm(role, "system")
            self.assertEqual(list(engine.ask_stream("question")), [("reply", [])])
            self.assertEqual(len(self.calls), 1)
            self.check_chat(GROK, 1000, effort)

    @isolated
    def test_legacy(self):
        for provider, model in (("openai", "gpt-4o-mini"), ("xai", "grok-4-fast-reasoning"),
                                ("xai", "grok-4-fast-non-reasoning")):
            self.send(provider=provider, model=model)
            self.check_chat(model, 1000, legacy=True)

    @isolated
    def test_preflight(self):
        for provider, limit in (("openai", 128001), ("google", 65537), ("xai", 128001),
                                (None, 65537)):
            with self.assertRaises(self.error):
                self.create(provider=provider, max_output_tokens=limit)
            self.assertEqual(self.calls, [])
            self.assertEqual(self.clients, [])

    @isolated
    def test_default_route(self):
        self.send(max_output_tokens=8192)
        self.check_google(8192)
        self.calls.clear()
        self.fail_primary = True
        chat = self.create(max_output_tokens=8192)
        self.assertEqual(chat.ask("question"), "reply")
        self.assertEqual(len(self.calls), 2)
        self.check_google(8192)
        self.check_chat(GROK, 8192, "none")


if __name__ == "__main__":
    unittest.main()
