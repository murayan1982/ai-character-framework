"""Offline Structured Outputs contract tests using SDK 2.31.0 and synthetic streams."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import inspect
import json
import sys
from threading import Event
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import framework
from framework import facade
from framework._structured_schema import (
    DataLimit, InvalidSchema, _Budget, freeze_schema, validate_instance,
)
from framework._structured_text import _parse
from tests.test_openai_generation_settings import FakeClient, LUNA


def record(**fields):
    return {"type": "object", "properties": fields, "required": list(fields),
            "additionalProperties": False}


def options(schema=None):
    return {"name": "sample", "schema": schema or record(
        values={"type": "array", "items": {"type": "integer"}},
        text={"type": "string"})}


BODY = '{"values":[1],"text":"確認事項[note]"}'


def chunk(content=None, finish=None, usage=None, **fields):
    from openai.types.chat.chat_completion_chunk import ChoiceDelta

    delta = ChoiceDelta.model_construct(content=content)
    for name, value in fields.items():
        setattr(delta, name, value)
    choice = SimpleNamespace(index=0, finish_reason=finish, delta=delta)
    return SimpleNamespace(choices=[choice], usage=usage)


class Stream:
    def __init__(self, chunks):
        self.chunks = chunks
        self.closed = 0

    def __iter__(self):
        yield from self.chunks

    def close(self):
        self.closed += 1


class StructuredOutputTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Match the existing Fake SDK isolation: restore the original module
        # registry after the class, including any SDK already in use.
        cls.enterClassContext(patch.dict(sys.modules))

    def setUp(self):
        import openai

        config = SimpleNamespace(app_preset="text_chat", character_name="demo",
                                 input_language_code="ja", output_language_code="en")
        self.sdk = openai.OpenAI
        self.clients = Mock(side_effect=self.fake_client)
        self.streams = []
        self.chunks = [chunk(BODY, "stop")]
        self.calls = []
        for mock in (patch.object(facade, "_load_facade_config", return_value=config),
                     patch.object(facade, "_build_system_instruction", return_value="system"),
                     patch("config.secrets.OPENAI_API_KEY", "fake-only"),
                     patch.object(openai, "OpenAI", self.clients)):
            mock.start()
            self.addCleanup(mock.stop)

    def fake_client(self, **kwargs):
        client = FakeClient(api_key=kwargs["api_key"])
        client.create = self.create
        return client

    def create(self, **kwargs):
        self.calls.append(deepcopy(kwargs))
        stream = Stream(self.chunks)
        self.streams.append(stream)
        return stream

    def session(self, **kwargs):
        params = dict(provider="openai", model=LUNA, structured_output=options())
        params.update(kwargs)
        session = framework.create_text_chat_session(**params)
        self.addCleanup(session.close)
        return session

    def test_t1_factory_and_rejection(self):
        param = inspect.signature(framework.create_text_chat_session).parameters["structured_output"]
        self.assertIs(param.kind, inspect.Parameter.KEYWORD_ONLY)
        self.assertIsNone(param.default)
        for kwargs in ({"model": None}, {"provider": None}, {"model": "gpt-4o-mini"},
                       {"provider": "google"}, {"provider": "OpenAI"}, {"provider": "openai "},
                       {"model": "gpt-6-luna "}, {"response_mode": "raw"}, {"max_output_tokens": 128001}):
            with self.subTest(kwargs=kwargs), self.assertRaises(facade.FacadeProviderError):
                self.session(**kwargs)
        for kwargs in ({"max_output_tokens": 0}, {"max_output_tokens": True}, {"max_output_tokens": 1.0},
                       {"provider": 1}, {"structured_output": {**options(), "strict": False}},
                       {"structured_output": {**options(), "name": "a b"}}):
            with self.subTest(kwargs=kwargs), self.assertRaises(facade.FacadeConfigError):
                self.session(**kwargs)
        self.clients.assert_not_called()
        s = self.session()
        with self.assertRaises(facade.FacadeProviderError):
            s.ask("question")
        with self.assertRaises(facade.FacadeProviderError):
            next(s.ask_stream("question"))
        for message in (None, " ", "\ud800", "x" * 131073):
            self.assertEqual(s.ask_result(message).public_error_code, "invalid_request")
        s.close()
        self.assertEqual(s.ask_result("question").public_error_code, "session_closed")
        self.assertEqual(self.calls, [])

    def test_t2_exact_request(self):
        for limit in (None, 1, 8192, 128000):
            s = self.session(max_output_tokens=limit)
            self.clients.assert_called_with(api_key="fake-only", max_retries=0)
            result = s.ask_result("question")
            self.assertEqual(result.text, BODY)
            self.assertEqual(self.calls[-1], dict(
                model=LUNA, stream=True, reasoning_effort="none", max_completion_tokens=limit or 1000,
                messages=[{"role": "system", "content": "system"}, {"role": "user", "content": "question"}],
                response_format={"type": "json_schema", "json_schema": {**options(), "strict": True}},
                stream_options={"include_usage": True}))
        self.assertEqual(len(self.calls), 4)

    def test_t2_fixed_sdk_serialization(self):
        import httpx
        import openai

        self.assertEqual(openai.__version__, "2.31.0")
        sent = []

        def reply(request):
            sent.append(json.loads(request.content))
            frames = []
            for choices, usage in (
                ([dict(index=0, delta={"role": "assistant"}, finish_reason=None)], None),
                ([dict(index=0, delta={"content": BODY}, finish_reason="stop")], None),
                ([], dict(prompt_tokens=10, completion_tokens=5, total_tokens=15)),
            ):
                frames.append("data: " + json.dumps(dict(
                    id="fake", created=1, model=LUNA, object="chat.completion.chunk",
                    choices=choices, usage=usage)) + "\n\n")
            return httpx.Response(200, headers={"content-type": "text/event-stream"},
                                  content=("".join(frames) + "data: [DONE]\n\n").encode())

        sdk = self.sdk
        transport = httpx.MockTransport(reply)
        with httpx.Client(transport=transport, trust_env=False) as http:
            with patch.object(openai, "OpenAI", side_effect=lambda **kw: sdk(http_client=http, **kw)):
                s = self.session(max_output_tokens=256)
                result = s.ask_result("question")
                self.assertEqual(s._llm.client.max_retries, 0)
                self.assertEqual((result.text, result.usage.total_tokens), (BODY, 15))
        self.assertEqual(sent, [dict(
            model=LUNA, stream=True, reasoning_effort="none", max_completion_tokens=256,
            messages=[{"role": "system", "content": "system"}, {"role": "user", "content": "question"}],
            response_format={"type": "json_schema", "json_schema": {**options(), "strict": True}},
            stream_options={"include_usage": True})])

    def test_t3_schema_limits_and_graph(self):
        ref = {"$ref": "#/$defs/node"}
        recursive = {**record(tree=ref), "$defs": {"node": {
            "anyOf": [record(leaf={"type": "boolean"}), record(child=ref)]}}}
        freeze_schema(options(recursive))
        self.assertTrue(validate_instance(recursive, {"tree": {"child": {"leaf": True}}}))
        for count in (8, 9):
            chain = {**record(n={"$ref": "#/$defs/d0"}), "$defs": {
                "d" + str(i): ({"$ref": "#/$defs/d" + str(i + 1)} if i + 1 < count
                               else {"type": "integer"}) for i in range(count)}}
            if count == 8:
                freeze_schema(options(chain))
            else:
                with self.assertRaises(InvalidSchema):
                    freeze_schema(options(chain))
        cycle = record()
        cycle["properties"]["x"] = cycle
        cycle["required"].append("x")
        for bad in (cycle, {**record(n=ref), "$defs": {"node": ref}},
                    {**record(n=ref), "$defs": {"node": record(child=ref)}},
                    record(x={"$ref": "https://invalid.test/schema"}), record(x={"type": "number"}),
                    record(x={"type": "string", "pattern": "(a+)+"}),
                    record(x={"type": "integer", "minimum": True}), record(x={"type": "string", "enum": ["x", "x"]}),
                    record(x={"type": "string", "enum": ["x" * 32768]}),
                    {**record(x={"type": "boolean"}), "required": []}):
            with self.subTest(kind=list(bad)), self.assertRaises(facade.FacadeConfigError):
                self.session(structured_output=options(bad))
        self.clients.assert_not_called()
        budget = _Budget()
        budget.reserve(65536)
        with self.assertRaises(InvalidSchema):
            budget.reserve()

    def test_t3_shapes_and_limits(self):
        schema = record(a={"anyOf": [record(x={"type": "string", "pattern": "^ID-[0-9]{3}$"}),
                                      record(y={"type": "integer", "minimum": 1, "maximum": 3})]},
                        b={"type": "array", "items": {"type": "boolean"}, "minItems": 1, "maxItems": 2})
        freeze_schema(options(schema))
        for value in ({"x": "ID-123"}, {"y": 1}):
            self.assertTrue(validate_instance(schema, {"a": value, "b": [True]}))
        for value in ({"x": "ID-0"}, {"y": True}, {"y": 4}, {"y": 1, "x": "ID-123"}):
            self.assertFalse(validate_instance(schema, {"a": value, "b": [True]}))
        self.assertFalse(validate_instance(schema, {"a": {"y": 1}, "b": []}))
        for raw in ("[" * 17 + "]" * 17, "[" + "0," * 8191 + "0]"):
            with self.assertRaises(DataLimit):
                _parse(raw)

    def test_t4_verbatim_and_history(self):
        s = self.session()
        for text in (BODY, ' \n {"values":[1],"text":"日本語\\"\\\\\\n[abc_123]"} \r\n',
                     json.dumps({"values": [1], "text": "[" + "a" * 150 + "]"})):
            for parts in ([text], list(text)):
                self.chunks = [chunk(x) for x in parts] + [chunk(finish="stop")]
                result = s.ask_result("question")
                self.assertEqual((result.outcome, result.text), ("completed", text))
                self.assertEqual(s._llm.history[-1]["content"], text)
                self.assertEqual(self.streams[-1].closed, 1)
        self.assertEqual(len(self.calls), 6)

    def test_t5_failure_table(self):
        from openai.types.chat.chat_completion_chunk import ChoiceDeltaFunctionCall, ChoiceDeltaToolCall

        s = self.session()
        failed = ("failed", "unknown", "provider_request_failed")
        bad_json = ("failed", "stop", "provider_request_failed")
        cases = [
            ([chunk(BODY, "length")], ("failed", "length", "provider_request_failed")),
            ([chunk(BODY, "content_filter")], ("blocked", "content_filter", None)),
            ([chunk(BODY, "stop", refusal="no")], ("rejected", "refused", None)),
            ([chunk(refusal="a"), chunk(refusal="b", finish="stop")], ("rejected", "refused", None)),
            ([chunk(BODY)], failed),
            ([chunk(BODY, "stop"), chunk(finish="stop")], failed),
            ([chunk(BODY, "unknown")], failed),
            ([chunk(BODY, "stop", tool_calls=[ChoiceDeltaToolCall(index=0)])], failed),
            ([chunk(BODY, "stop", function_call=ChoiceDeltaFunctionCall())], failed),
            ([chunk(BODY, "stop", function_call={})], failed),
            ([chunk(BODY, "stop", role="")], failed),
            ([chunk(BODY, "stop", role="user")], failed),
            ([chunk(BODY, "stop", refusal=0)], failed),
            ([chunk(BODY, "stop", tool_calls=())], failed),
            ([chunk(1, "stop")], failed),
            ([chunk(" " * 131073, "stop")], ("failed", "error", "provider_request_failed")),
            ([chunk(" \r\n", "stop")], ("failed", "stop", "empty_response")),
            ([chunk(finish="stop", role="assistant")], ("failed", "stop", "empty_response")),
        ]
        for text in ("{}", "{", BODY + "{}", "\ufeff" + BODY, '{"text":"a","text":"b"}',
                     '{"values":[NaN]}', '{"values":[1.0]}', '{"values":[1e0]}',
                     '{"values":[true],"text":"a"}', '{"values":[1],"text":"\\ud800"}'):
            cases.append(([chunk(text, "stop")], bad_json))
        for index in (1, True):
            wrong = chunk(BODY, "stop")
            wrong.choices[0].index = index
            cases.append(([wrong], failed))
        multiple = chunk(BODY, "stop")
        multiple.choices *= 2
        cases.append(([multiple], failed))
        for i, (self.chunks, expected) in enumerate(cases):
            with self.subTest(case=i):
                result = s.ask_result("question")
                self.assertEqual((result.outcome, result.finish_reason, result.public_error_code), expected)
                self.assertIsNone(result.text)
                self.assertFalse(result.retryable)
                self.assertEqual(len(s._llm.history), 1)
                self.assertEqual(self.streams[-1].closed, 1)
        self.assertEqual(len(self.calls), len(cases))

    def test_t5_stream_errors(self):
        def broken():
            yield chunk(BODY, "stop")
            raise ConnectionError("private")

        s = self.session()
        self.chunks = broken()
        result = s.ask_result("question")
        self.assertEqual((result.outcome, result.finish_reason, result.text), ("failed", "error", None))
        self.assertEqual(self.streams[-1].closed, 1)
        with patch.object(Stream, "close", side_effect=RuntimeError("secret")) as close:
            self.chunks = [chunk(BODY, "stop")]
            self.assertEqual(s.ask_result("question").finish_reason, "error")
            close.assert_called_once()
        with patch.object(s._llm.client, "create", side_effect=TimeoutError("private")) as create:
            self.assertEqual(s.ask_result("question").public_error_code, "timeout")
            create.assert_called_once()
        self.assertEqual(len(s._llm.history), 1)

    def test_t6_optional_and_usage(self):
        s = self.session()
        usage = SimpleNamespace(prompt_tokens=4, completion_tokens=True, total_tokens=-1)
        end = SimpleNamespace(choices=[], usage=SimpleNamespace(completion_tokens=5))
        self.chunks = [chunk(role="assistant"), chunk(), chunk("", refusal="", tool_calls=[]),
                       chunk(BODY, "stop", usage=usage), end]
        result = s.ask_result("question")
        self.assertEqual(result.text, BODY)
        self.assertEqual((result.usage.input_tokens, result.usage.output_tokens, result.usage.total_tokens),
                         (4, 5, None))
        for self.chunks in ([end], [end, chunk(BODY, "stop")],
                            [chunk(BODY, "stop"), end, end], [SimpleNamespace(choices=[], usage=None)]):
            result = s.ask_result("question")
            self.assertEqual((result.outcome, result.finish_reason), ("failed", "unknown"))
        self.chunks = [chunk(BODY, "stop")]
        self.assertIsNone(s.ask_result("question").usage)

    def test_t7_cancel_boundaries(self):
        for action in ("interrupt", "reset", "close"):
            for point in ("before", "authorized", "receiving", "validated", "completed"):
                with self.subTest(action=action, point=point):
                    self.calls.clear()
                    self.streams.clear()
                    s = self.session()
                    reached, release = Event(), Event()
                    events = []
                    s.on_realtime_event(lambda event: events.append(event.type.name))

                    def pause():
                        reached.set()
                        if not release.wait(5):
                            raise RuntimeError("timeout")

                    def started(event):
                        if point == "before" and event.type == "response_started":
                            pause()
                        if point == "completed" and event.type == "response_completed":
                            pause()

                    s.on_event(started)
                    original = s._llm.client.create

                    def send(**kwargs):
                        if point == "authorized":
                            pause()
                        return original(**kwargs)

                    s._llm.client.create = send

                    def pieces():
                        yield chunk(BODY, usage=SimpleNamespace(prompt_tokens=7))
                        if point == "receiving":
                            pause()
                        yield chunk(finish="stop", usage=SimpleNamespace(prompt_tokens=11))

                    self.chunks = pieces()
                    from framework import _structured_text
                    validate = _structured_text.validate_instance

                    def checked(*args):
                        valid = validate(*args)
                        if point == "validated":
                            pause()
                        return valid

                    with patch.object(_structured_text, "validate_instance", checked):
                        with ThreadPoolExecutor(1) as pool:
                            future = pool.submit(s.ask_result, "question")
                            try:
                                self.assertTrue(reached.wait(5))
                                self.assertEqual(s.ask_result("second").public_error_code, "invalid_request")
                                getattr(s, action)()
                            finally:
                                release.set()
                            result = future.result(timeout=5)
                    self.assertEqual(len(self.calls), int(point != "before"))
                    self.assertTrue(all(stream.closed == 1 for stream in self.streams))
                    self.assertEqual(result.is_completed, point == "completed")
                    self.assertEqual(events.count("TURN_COMPLETED") + events.count("TURN_INTERRUPTED"), 1)
                    self.assertEqual(len(s._llm.history), 0 if action == "close" else
                                     3 if point == "completed" and action == "interrupt" else 1)
                    if point == "receiving":
                        self.assertEqual(result.usage.input_tokens, 7)
                    if action == "close":
                        self.assertEqual(events[-1], "SESSION_CLOSED")

    def test_t8_session_isolation_and_reentry(self):
        source = options()
        first = self.session(structured_output=source)
        second = self.session(structured_output={**options(), "name": "second"})
        source["schema"].clear()
        self.assertNotIn("sample", repr(first._settings))
        events = []
        first.on_event(lambda event: events.append(event))
        first.on_event(lambda event: first.reset() if event.type == "response_completed" else None)
        with ThreadPoolExecutor(2) as pool:
            results = list(pool.map(lambda s: s.ask_result("private-input"), (first, second)))
        self.assertTrue(all(r.is_completed for r in results))
        self.assertEqual({call["response_format"]["json_schema"]["name"] for call in self.calls},
                         {"sample", "second"})
        self.assertEqual([event.type for event in events], ["response_started", "response_completed", "reset"])
        self.assertNotIn("private-input", repr(events))
        self.assertNotIn(BODY, repr(events))
        self.assertEqual(len(first._llm.history), 1)
        self.assertEqual(len(second._llm.history), 3)
        self.chunks = [chunk("{}", "stop")]
        self.assertTrue(second.ask_result("failed").is_failed)
        self.chunks = [chunk(BODY, "stop")]
        self.assertTrue(second.ask_result("next").is_completed)
        self.assertEqual([m["content"] for m in self.calls[-1]["messages"]],
                         ["system", "private-input", BODY, "next"])

    def test_t3_graph_and_work_boundaries(self):
        defs = {"leaf": {"type": "boolean"}}
        for level in range(6):
            child = "leaf" if level == 0 else f"d{level-1}"
            ref = {"$ref": "#/$defs/" + child}
            defs[f"d{level}"] = {"anyOf": [ref] * 8}
        freeze_schema(options({**record(x={"$ref": "#/$defs/d5"}), "$defs": defs}))
        a, b = ({"$ref": "#/$defs/" + key} for key in ("a", "b"))
        mutual = {**record(x=a), "$defs": {
            "a": {"anyOf": [record(next=b), record(end={"type": "boolean"})]},
            "b": record(next=a)}}
        freeze_schema(options(mutual))
        self.assertTrue(validate_instance(mutual, {"x": {"next": {"next": {"end": True}}}}))
        for bad in ({"type": "string", "minLength": 2, "maxLength": 1},
                    {"type": "string", "pattern": "^x[0-9]{129}$"},
                    {"type": "string", "enum": list(map(str, range(129)))},
                    {"type": "array", "items": {"type": "integer"}, "maxItems": 1025},
                    {"type": "integer", "maximum": 2**53},
                    {"type": "string", "unknown": None},
                    {"type": "string", "enum": ["\ud800"]},
                    {"type": "string", "enum": [float("inf")]},
                    {"type": "string", "enum": ["x" * 24000]}):
            with self.assertRaises(facade.FacadeConfigError):
                self.session(structured_output=options(record(x=bad)))
        self.clients.assert_not_called()

    def test_t5_failure_events_and_codes(self):
        import httpx
        import openai

        s = self.session()
        seen = []
        s.on_realtime_event(lambda event: seen.append(event.type.name))
        for error, expected in ((openai.AuthenticationError, "authentication_required"),
                                (openai.RateLimitError, "rate_limited")):
            response = httpx.Response(401, request=httpx.Request("POST", "https://example.invalid"))
            with patch.object(s._llm.client, "create",
                              side_effect=error("private", response=response, body=None)) as create:
                result = s.ask_result("private")
                self.assertEqual(result.public_error_code, expected)
                self.assertNotIn("private", repr(result))
                create.assert_called_once()
        self.assertEqual(seen.count("TURN_FAILED"), 2)
        self.assertNotIn("RESPONSE_COMPLETED", seen)
        self.assertEqual(len(s._llm.history), 1)

    def test_t7_wrong_turn_and_callback_failure(self):
        from framework.identity import TurnId
        from framework.output_control import InterruptRequest, InterruptOutcome

        s = self.session()
        received = []

        def on_start(event):
            if event.type == "response_started":
                received.append(s.interrupt_result(InterruptRequest(turn_id=TurnId.new())).outcome)
                raise ValueError("private")

        s.on_event(on_start)
        self.assertTrue(s.ask_result("question").is_completed)
        self.assertEqual(received, [InterruptOutcome.NO_ACTIVE_TURN])
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(len(s._llm.history), 3)

    def test_t8_sdk_mutation_reset_and_schema_reuse(self):
        s = self.session()
        original = s._llm.client.create

        def mutate(**kwargs):
            stream = original(**kwargs)
            kwargs["response_format"]["json_schema"]["schema"].clear()
            kwargs["messages"].clear()
            return stream

        s._llm.client.create = mutate
        self.assertTrue(s.ask_result("first").is_completed)
        self.assertEqual(len(s._llm.history), 3)
        s.reset()
        self.assertTrue(s.ask_result("next").is_completed)
        self.assertEqual([m["content"] for m in self.calls[-1]["messages"]], ["system", "next"])
        self.assertEqual(self.calls[0]["response_format"], self.calls[1]["response_format"])
        self.assertEqual(len(self.calls), 2)

    @staticmethod
    def evaluation_case():
        # Each integer visits anyOf, seven nonmatching branches and one integer branch.
        # The root, outer array and fourteen inner arrays add sixteen positions.
        item = {"anyOf": [{"type": "string", "enum": [str(i)]} for i in range(7)]
                         + [{"type": "integer"}]}
        schema = record(groups={"type": "array", "items": {"type": "array", "items": item}})
        return schema, {"groups": [[1] * 520 for _ in range(14)]}

    def test_r1_t1_logical_positions_and_reference_reuse(self):
        from framework import _structured_schema as validator

        for kind, scalar in (("integer", 1), ("boolean", True)):
            with self.subTest(kind=kind):
                ref = {"$ref": "#/$defs/scalar"}
                shape = record(values={"type": "array", "items": {
                    "anyOf": [ref, ref, {"type": kind}]}})
                shape["$defs"] = {"scalar": {"type": kind, "enum": [False] if scalar is True else [0]}}
                shape = json.loads(freeze_schema(options(shape)))["schema"]
                values = json.loads(json.dumps({"values": [scalar] * 4}))
                with patch.object(validator, "_matches", wraps=validator._matches) as matches:
                    self.assertTrue(validate_instance(shape, values))
                # Two distinct schema positions per element, plus the root and array.
                self.assertEqual(matches.call_count, 10)

    def test_r1_t2_evaluation_boundary(self):
        schema, data = self.evaluation_case()
        schema = json.loads(freeze_schema(options(schema)))["schema"]
        self.assertTrue(validate_instance(schema, json.loads(json.dumps(data))))
        data["groups"].append([])
        with self.assertRaises(DataLimit):
            validate_instance(schema, json.loads(json.dumps(data)))

    def test_r1_t3_t4_t9_public_limits_and_recovery(self):
        schema, data = self.evaluation_case()
        s = self.session(structured_output=options(schema))
        events = []
        s.on_realtime_event(lambda event: events.append(event.type.name))
        exact = json.dumps(data)
        data["groups"].append([])
        oversize = (" " * 131073, "[" * 17 + "]" * 17, "[" + "0," * 8191 + "0]", json.dumps(data))
        for text, reason in [(text, "error") for text in oversize] + [
                ('{"groups":', "stop"), ('{"groups":[[false]]}', "stop")]:
            with self.subTest(reason=reason, length=len(text)):
                self.chunks = [chunk(text, "stop")]
                events.clear()
                result = s.ask_result("question")
                self.assertEqual((result.outcome, result.finish_reason, result.public_error_code,
                                  result.text, result.retryable),
                                 ("failed", reason, "provider_request_failed", None, False))
                self.assertEqual(len(s._llm.history), 1)
                self.assertEqual(events.count("TURN_FAILED"), 1)
                self.assertNotIn("TURN_COMPLETED", events)
                self.assertEqual(self.streams[-1].closed, 1)
        self.chunks = [chunk(exact, "stop")]
        self.assertEqual(s.ask_result("next").text, exact)
        self.assertEqual([entry["content"] for entry in s._llm.history], ["system", "next", exact])

    def test_r1_t5_t6_t7_cancel_before_stream_read_and_during_receive(self):
        for action in ("interrupt", "reset", "close"):
            for point in ("create", "read"):
                with self.subTest(action=action, point=point):
                    s = self.session()
                    events = []
                    s.on_realtime_event(lambda event: events.append(event.type.name))
                    ready, release = Event(), Event()
                    reads = []
                    original = s._llm.client.create
                    before = len(self.calls)

                    def pause():
                        ready.set()
                        if not release.wait(5):
                            raise TimeoutError

                    def create(**args):
                        stream = original(**args)
                        if point == "create":
                            pause()
                        return stream

                    def receive():
                        reads.append("first")
                        yield chunk(BODY, usage=SimpleNamespace(prompt_tokens=7))
                        reads.append("pending")
                        pause()
                        yield chunk("late", "stop", usage=SimpleNamespace(prompt_tokens=99))
                        reads.append("extra")
                        yield chunk(refusal="late")

                    self.chunks = receive()
                    s._llm.client.create = create
                    with ThreadPoolExecutor(1) as pool:
                        future = pool.submit(s.ask_result, "question")
                        try:
                            self.assertTrue(ready.wait(5))
                            getattr(s, action)()
                        finally:
                            release.set()
                        result = future.result(timeout=5)
                    self.assertEqual(len(self.calls) - before, 1)
                    self.assertEqual(reads, [] if point == "create" else ["first", "pending"])
                    self.assertEqual(self.streams[-1].closed, 1)
                    self.assertEqual(result.outcome, "interrupted" if action == "interrupt" else "cancelled")
                    self.assertEqual((result.finish_reason, result.text), ("interrupted", None))
                    self.assertEqual(result.usage.input_tokens if result.usage else None,
                                     None if point == "create" else 7)
                    self.assertEqual(len(s._llm.history), 0 if action == "close" else 1)
                    self.assertEqual(events.count("TURN_INTERRUPTED"), 1)
                    self.assertNotIn("TURN_COMPLETED", events)
                    self.assertNotIn("TURN_FAILED", events)

    def test_r1_t8_t9_compound_failures(self):
        s = self.session()
        events = []
        s.on_realtime_event(lambda event: events.append(event.type.name))
        stop = chunk(BODY, "stop")
        refused = chunk(refusal="no")
        filtered = chunk(finish="content_filter")
        length = chunk(BODY, "length")
        multi = chunk(BODY, "stop")
        multi.choices += chunk().choices
        cases = [
            ([stop, refused], "rejected", "refused"),
            ([stop, filtered], "blocked", "content_filter"),
            ([filtered, refused], "rejected", "refused"),
            ([length, stop], "failed", "unknown"),
            ([stop, chunk("extra")], "failed", "unknown"),
            ([multi], "failed", "unknown"),
            ([stop, chunk(refusal=1)], "failed", "unknown"),
            ([refused, chunk("x" * 131073, "stop")], "failed", "error"),
        ]
        for self.chunks, outcome, reason in cases:
            with self.subTest(outcome=outcome, reason=reason):
                events.clear()
                result = s.ask_result("question")
                self.assertEqual((result.outcome, result.finish_reason), (outcome, reason))
                self.assertIsNone(result.text)
                self.assertFalse(result.retryable)
                self.assertEqual(events.count("TURN_FAILED"), 1)
                self.assertNotIn("TURN_COMPLETED", events)
                self.assertEqual(len(s._llm.history), 1)
        self.chunks = [stop]
        self.assertEqual(s.ask_result("next").text, BODY)
        self.assertEqual(len(s._llm.history), 3)
