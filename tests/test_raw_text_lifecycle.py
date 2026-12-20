"""Deterministic raw turn boundaries using the HISTORY offline fixture."""

import unittest
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Event
from unittest.mock import patch

from framework import facade
from framework._text_generation_result import _RawRequest
from tests import test_raw_text_history as history
from tests.test_raw_text_generation import Stream, chat


POINTS = ("RESPONSE_DELTA", "response_chunk", "responding")
ACTIONS = ("interrupt_result", "reset", "close")
TIMEOUT = 5


class LifecycleTests(unittest.TestCase):
    def setUp(self):
        self.fixture = history.RawHistoryTests()
        self.addCleanup(self.fixture.doCleanups)
        self.fixture.setUp()

    def session(self, items=None, cleanup=None):
        session = self.fixture.session()
        session._llm.client.response = Stream(
            [chat("ok", "stop")] if items is None else items, cleanup)
        return session

    def released(self, session):
        self.assertFalse(session._generation_requests)
        self.assertIsNone(session._active_realtime_turn_context)
        self.assertEqual(session._callback_failure_count, 0)

    def observe(self, point, action, *, threaded=False):
        session = self.session()
        trace = []
        entered, resume = Event(), Event()
        operations = []

        def operate():
            trace.append("op.start")
            result = getattr(session, action)()
            operations.append(result.outcome.name if result is not None else "returned")
            trace.append("op.end")

        def record(who, kind):
            trace.append(who + "." + kind)
            if who == "A" and kind == point and not entered.is_set():
                entered.set()
                if threaded:
                    if not resume.wait(TIMEOUT):
                        raise TimeoutError
                else:
                    operate()
                trace.append("A.return")

        for who in ("A", "B"):
            session.on_realtime_event(lambda e, w=who: record(w, e.type.name))
            session.on_event(lambda e, w=who: record(w, e.type))
            session.on_state_change(lambda e, w=who: record(w, e.new_state))

        if threaded:
            with ThreadPoolExecutor(2) as pool:
                turn = pool.submit(session.ask_result, "q")
                try:
                    self.assertTrue(entered.wait(TIMEOUT))
                    pool.submit(operate).result(timeout=TIMEOUT)
                finally:
                    resume.set()
                result = turn.result(timeout=TIMEOUT)
        else:
            result = session.ask_result("q")
        self.released(session)
        self.assertEqual(len(operations), 1)
        self.assertLess(trace.index("op.end"), trace.index("A.return"))
        return dict(point=point, action=action, trace=trace, operation=operations[0],
                    outcome=result.outcome, code=result.public_error_code,
                    success_text=result.text == "ok", retryable=result.retryable,
                    state=session._state, history=len(session._raw_history),
                    sends=len(session._llm.client.payloads), failures=session._callback_failure_count)

    def check_observation(self, row):
        early = row["point"] == "responding"
        interrupt = row["action"] == "interrupt_result"
        close = row["action"] == "close"
        trace = row["trace"]
        self.assertEqual(row["operation"], ("ACCEPTED" if early else "NO_ACTIVE_TURN")
                         if interrupt else "returned")
        self.assertEqual(row["outcome"], ("failed" if close else "interrupted")
                         if early else "completed")
        self.assertEqual(row["code"], ("session_closed" if close else "request_cancelled")
                         if early else None)
        self.assertEqual(row["success_text"], not early)
        self.assertFalse(row["retryable"])
        self.assertEqual(row["sends"], int(not early))
        self.assertEqual(row["history"], int(interrupt and not early))
        self.assertEqual(row["state"], "closed" if close else "idle")
        for who in ("A.", "B."):
            self.assertEqual(trace.count(who + "TURN_INTERRUPTED"), int(early and not close))
            self.assertEqual(trace.count(who + "SESSION_CLOSED"), int(close))
            self.assertEqual(trace.count(who + "TURN_COMPLETED"), int(interrupt and not early))
        if not interrupt:
            self.assertNotIn("B." + row["point"], trace)
            self.assertTrue(all(entry in ("A.return", "A.TURN_INTERRUPTED", "B.TURN_INTERRUPTED")
                                for entry in trace[trace.index("op.end") + 1:]), trace)

    def test_reentrant_matrix(self):
        for point in POINTS:
            for action in ACTIONS:
                with self.subTest(point=point, action=action):
                    self.check_observation(self.observe(point, action))

    def test_cross_thread_matrix(self):
        for point in POINTS:
            for action in ("reset", "close"):
                with self.subTest(point=point, action=action):
                    self.check_observation(self.observe(point, action, threaded=True))

    def test_commit_boundary(self):
        for after in (False, True):
            for action in ACTIONS:
                with self.subTest(after=after, action=action):
                    s = self.session([chat("ok", "stop"), history.tail("openai", 8)])
                    stream = s._llm.client.response
                    events = []
                    s.on_realtime_event(lambda e: events.append(e.type.name))
                    ready, resume = Event(), Event()
                    owner, name = (facade, "_notify_raw") if after else (_RawRequest, "execute")
                    original = getattr(owner, name)

                    def pause(*args):
                        done = None if after else original(*args)
                        ready.set()
                        if not resume.wait(TIMEOUT):
                            raise TimeoutError
                        return original(*args) if after else done

                    with patch.object(owner, name, pause), ThreadPoolExecutor(1) as pool:
                        job = pool.submit(s.ask_result, "pending")
                        try:
                            self.assertTrue(ready.wait(TIMEOUT))
                            stream.close.assert_called_once_with()
                            self.assertTrue(next(iter(s._generation_requests))._released)
                            self.assertEqual(len(s._raw_history), int(after))
                            self.assertEqual(s.ask_result("other").public_error_code, "invalid_request")
                            operation = getattr(s, action)()
                            if action == "interrupt_result":
                                self.assertEqual(operation.outcome.name,
                                                 "NO_ACTIVE_TURN" if after else "ACCEPTED")
                            if action == "close":
                                self.assertEqual(s.last_close_result.active_turn_terminalized, not after)
                        finally:
                            resume.set()
                        result = job.result(timeout=TIMEOUT)
                    self.released(s)
                    self.assertEqual(result.usage.total_tokens, 8)
                    self.assertEqual(result.text, "ok" if after else None)
                    self.assertEqual(result.public_error_code, None if after else
                                     "session_closed" if action == "close" else "request_cancelled")
                    self.assertEqual(len(s._raw_history), int(after and action == "interrupt_result"))
                    self.assertEqual(events.count("TURN_COMPLETED"), int(after and action == "interrupt_result"))
                    self.assertEqual(events.count("TURN_INTERRUPTED"), int(not after and action != "close"))
                    if action != "close":
                        s._llm.client.response = Stream([chat("next", "stop")])
                        self.assertIsNone(s.ask_result("follow").usage)

    def test_entries_and_late_chunks(self):
        for method in history.ENTRIES:
            for mode in ("success", "error", "cancel"):
                with self.subTest(method=method, mode=mode):
                    s = self.session()
                    events = []
                    s.on_realtime_event(lambda e: events.append(e.type.name))

                    def source():
                        yield chat("ok")
                        if mode == "cancel":
                            s.interrupt()
                            yield chat("late", "stop")
                        else:
                            yield chat(reason="stop")

                    stream = Stream(source(), RuntimeError("cleanup") if mode == "error" else None)
                    s._llm.client.response = stream
                    ok = mode == "success"
                    if method == "ask_result":
                        result = s.ask_result("q")
                        self.assertEqual(result.outcome, {"success": "completed", "error": "failed",
                                                          "cancel": "interrupted"}[mode])
                        self.assertEqual(result.text, "ok" if ok else None)
                        self.assertFalse(result.retryable)
                    elif not ok:
                        with self.assertRaises(facade.FacadeProviderError) as caught:
                            value = getattr(s, method)("q")
                            if method == "ask_stream":
                                next(value)
                        self.assertNotIn("cleanup", str(caught.exception))
                    elif method == "ask":
                        self.assertEqual(s.ask("q"), "ok")
                    else:
                        iterator = s.ask_stream("q")
                        self.assertEqual(next(iterator), "ok")
                        self.released(s)
                        self.assertEqual(events[-1], "TURN_COMPLETED")
                        self.assertEqual(list(iterator), [])
                    self.released(s)
                    stream.close.assert_called_once_with()
                    terminal = {"success": "TURN_COMPLETED", "error": "TURN_FAILED",
                                "cancel": "TURN_INTERRUPTED"}[mode]
                    self.assertEqual([e for e in events if e.startswith("TURN_")
                                      and e != "TURN_STARTED"], [terminal])
                    self.assertEqual(events.count("RESPONSE_DELTA"), int(ok))
                    self.assertEqual(len(s._raw_history), int(ok))

    def test_stop_remaining_subscribers(self):
        points = ("TURN_STARTED", "RESPONSE_STARTED", "response_started",
                  "RESPONSE_COMPLETED", "response_completed", "TURN_COMPLETED",
                  "error_state", "TURN_FAILED", "error", "interrupted", "TURN_INTERRUPTED", "idle")
        for point in points:
            for action in ("close", "reset"):
                with self.subTest(point=point, action=action):
                    failure = point in ("error_state", "TURN_FAILED", "error")
                    cancel = point in ("interrupted", "TURN_INTERRUPTED")
                    s = self.session([TimeoutError()] if failure else None)
                    seen = []
                    if cancel:
                        s.on_state_change(lambda e: s.interrupt() if e.new_state == "responding" else None)

                    def record(who, kind):
                        seen.append((who, kind))
                        if who == "A" and kind == point:
                            getattr(s, action)()

                    for who in ("A", "B"):
                        s.on_realtime_event(lambda e, w=who: record(w, e.type.name))
                        s.on_event(lambda e, w=who: record(w, e.type))
                        s.on_state_change(lambda e, w=who: record(
                            w, "error_state" if e.new_state == "error" else e.new_state))
                    result = s.ask_result("q")
                    self.released(s)
                    self.assertEqual(seen.count(("A", point)), 1)
                    self.assertNotIn(("B", point), seen)
                    early = point in points[:3]
                    self.assertEqual(result.outcome, ("failed" if action == "close" else "interrupted")
                                     if early else "failed" if failure else
                                     "interrupted" if cancel else "completed")
                    self.assertEqual(len(s._llm.client.payloads), int(not early and not cancel))
                    self.assertEqual(s._state, "closed" if action == "close" else "idle")
                    self.assertFalse(s._raw_history)

    def test_reentry_and_history(self):
        s = self.session()
        other = self.session()
        rejected = []
        states = []

        def check():
            rejected.append(s.ask_result("nested").public_error_code)

        def state(event):
            states.append(event.new_state)
            if event.new_state == "idle":
                check()

        s.on_state_change(state)
        s.on_event(lambda e: check() if e.type == "response_chunk" else None)
        s.on_realtime_event(lambda e: check() if e.type.name == "TURN_COMPLETED" else None)
        self.assertEqual(s.ask("first"), "ok")
        self.assertEqual(rejected, ["invalid_request"] * 3)
        s._llm.client.response = Stream([TimeoutError()])
        self.assertFalse(s.ask_result("bad").is_completed)
        self.assertEqual(other.ask("isolated"), "ok")
        s._llm.client.response = Stream([chat("final", "stop")])
        self.assertEqual(s.ask("last"), "final")
        self.assertEqual(states, ["responding", "idle", "responding", "error", "idle",
                                  "responding", "idle"])
        self.assertEqual(s._raw_history, (("first", "ok"), ("last", "final")))
        self.assertEqual(other._raw_history, (("isolated", "ok"),))
        self.assertEqual(len(s._llm.client.payloads), 3)
        self.assertEqual(s._llm.client.payloads[-1][0][1:],
                         [("user", "first"), ("assistant", "ok"), ("user", "last")])
        self.released(s)

    def test_interrupt_target_and_control_reentry(self):
        s = self.session()
        self.assertTrue(s.interrupt())
        self.assertEqual(s.interrupt_result().outcome.name, "NO_ACTIVE_TURN")
        turns, outcomes, controls = [], [], []

        def callback(event):
            if event.type.name == "TURN_STARTED":
                turns.append(event.turn_id)
                if len(turns) == 2:
                    old = facade.InterruptRequest(turn_id=turns[0])
                    outcomes.append(s.interrupt_result(old).outcome.name)
                if len(turns) == 3:
                    outcomes.append(s.interrupt_result().outcome.name)
            if event.type.name == "INTERRUPT_REQUESTED":
                controls.append(s.interrupt_result(facade.InterruptRequest(turn_id=turns[0])).outcome.name)

        s.on_realtime_event(callback)
        for i in range(3):
            s._llm.client.response = Stream([chat("ok", "stop")])
            self.assertEqual(s.ask_result("q").is_completed, i != 2)
        self.assertEqual(outcomes, ["NO_ACTIVE_TURN", "ACCEPTED"])
        self.assertEqual(controls, ["NO_ACTIVE_TURN"] * 2)
        self.assertEqual(len(s._raw_history), 2)
        self.released(s)
        s.close()
        self.assertTrue(s.interrupt())
        self.assertEqual(s.interrupt_result().outcome.name, "ALREADY_CLOSED")
        self.assertEqual(len(controls), 2)
        self.assertFalse(s._raw_history)

    def test_parallel_and_nested_close(self):
        s = self.session()
        events = []
        gate = Barrier(3, timeout=TIMEOUT)
        entered, resume = Event(), Event()

        def watch(e):
            events.append(e.type.name)
            if e.type.name == "SESSION_CLOSED":
                s.close()
            if e.type.name == "RESPONSE_DELTA":
                entered.set()
                if not resume.wait(TIMEOUT):
                    raise TimeoutError

        def close():
            gate.wait()
            s.close()

        s.on_realtime_event(watch)
        with ThreadPoolExecutor(3) as pool:
            job = pool.submit(s.ask_result, "q")
            try:
                self.assertTrue(entered.wait(TIMEOUT))
                closers = [pool.submit(close) for _ in range(2)]
                gate.wait()
                for closer in closers:
                    closer.result(timeout=TIMEOUT)
            finally:
                resume.set()
            self.assertEqual(job.result(timeout=TIMEOUT).text, "ok")
        s.close()
        s.reset()
        self.assertEqual(events.count("SESSION_CLOSED"), 1)
        self.assertEqual(events[-1], "SESSION_CLOSED")
        self.assertEqual(s._state, "closed")
        self.assertEqual(s.ask_result("late").public_error_code, "session_closed")
        s._llm.client.response.close.assert_called_once_with()
        self.released(s)

    def test_reset_during_sdk(self):
        for close in (False, True):
            with self.subTest(close=close):
                s = self.session()
                entered, resume = Event(), Event()
                events = []
                s.on_event(lambda e: events.append(e.type))

                def blocked():
                    entered.set()
                    if not resume.wait(TIMEOUT):
                        raise TimeoutError
                    if not close:
                        raise ValueError("reset")

                with patch.object(s._llm, "reset_session", blocked), ThreadPoolExecutor(1) as pool:
                    job = pool.submit(s.reset)
                    try:
                        self.assertTrue(entered.wait(TIMEOUT))
                        self.assertEqual(s.ask_result("q").public_error_code, "invalid_request")
                        self.assertFalse(s._llm.client.payloads)
                        if close:
                            s.close()
                    finally:
                        resume.set()
                    if close:
                        job.result(timeout=TIMEOUT)
                    else:
                        with self.assertRaises(ValueError):
                            job.result(timeout=TIMEOUT)
                self.assertNotIn("reset", events)
                self.assertEqual(s._state, "closed" if close else "idle")
                if not close:
                    self.assertEqual(s.ask("recovered"), "ok")
                self.released(s)

    def test_reset_generation(self):
        for second in ("close", "reset"):
            with self.subTest(second=second):
                s = self.session()
                events = []
                s.on_realtime_event(lambda e: events.append(e.type.name))
                s.on_event(lambda e: s.reset() if e.type == "reset" else None)

                def source():
                    yield chat("discard")
                    s.reset()
                    getattr(s, second)()
                    yield chat("late", "stop")

                s._llm.client.response = Stream(source())
                result = s.ask_result("q")
                self.assertEqual(result.public_error_code, "session_closed" if second == "close"
                                 else "request_cancelled")
                self.assertNotIn("TURN_INTERRUPTED", events)
                self.assertNotIn("RESPONSE_DELTA", events)
                self.assertFalse(s._raw_history)
                self.released(s)

    def test_isolation_and_subscription_snapshot(self):
        s = self.session()
        events = []

        def first(e):
            if e.type.name == "RESPONSE_DELTA":
                s.on_realtime_event(lambda item: events.append(("new", item.type.name)))
                raise ValueError("subscriber")

        s.on_realtime_event(first)
        s.on_realtime_event(lambda e: events.append(("B", e.type.name)))
        self.assertEqual(s.ask("q"), "ok")
        self.assertEqual(s._callback_failure_count, 1)
        self.assertEqual(events[-5:], [
            ("B", "RESPONSE_DELTA"), ("B", "RESPONSE_COMPLETED"),
            ("new", "RESPONSE_COMPLETED"), ("B", "TURN_COMPLETED"), ("new", "TURN_COMPLETED")])

    def test_control_notifications_stop_at_close(self):
        for point in ("reset", "interrupt_requested", "INTERRUPT_REQUESTED"):
            with self.subTest(point=point):
                s = self.session()
                seen = []

                def record(who, kind):
                    seen.append((who, kind))
                    if who == "A" and kind == point:
                        s.close()

                for who in ("A", "B"):
                    s.on_event(lambda event, w=who: record(w, event.type))
                    s.on_realtime_event(lambda event, w=who: record(w, event.type.name))
                if point == "reset":
                    s.reset()
                else:
                    self.assertTrue(s.interrupt())
                self.assertEqual(seen.count(("A", point)), 1)
                self.assertNotIn(("B", point), seen)
                count = len(seen)
                s.reset()
                self.assertTrue(s.interrupt())
                self.assertEqual(len(seen), count)
                self.assertTrue(s.is_closed)
                self.released(s)

    def test_interrupt_after_failed_or_cancelled_commit(self):
        for cancel in (True, False):
            with self.subTest(cancel=cancel):
                s = self.session([TimeoutError()])
                results = []
                terminals = []

                def observe(event):
                    kind = event.type.name
                    if cancel and kind == "TURN_STARTED":
                        results.append(s.interrupt_result().outcome.name)
                    if kind in ("TURN_FAILED", "TURN_INTERRUPTED"):
                        terminals.append(kind)
                        results.append(s.interrupt_result().outcome.name)

                s.on_realtime_event(observe)
                result = s.ask_result("q")
                self.assertEqual(results, (["ACCEPTED"] if cancel else []) + ["NO_ACTIVE_TURN"])
                self.assertEqual(terminals, ["TURN_INTERRUPTED" if cancel else "TURN_FAILED"])
                self.assertEqual(result.public_error_code, "request_cancelled" if cancel else "timeout")
                self.assertFalse(s._raw_history)
                self.released(s)

    def _close_race(self, point, failures=(), *, close_first=False):
        session = self.session()
        self.assertEqual(session._callback_failure_count, 0)
        normal_in, normal_out = Event(), Event()
        close_in, close_out = Event(), Event()
        trace, raised, expired = [], [], []

        def notify(label):
            trace.append(label)
            if label == "normal":
                normal_in.set()
                if not normal_out.wait(TIMEOUT):
                    expired.append(label)
            elif label == "canonical":
                close_in.set()
                if not close_out.wait(TIMEOUT):
                    expired.append(label)
            if label in failures:
                raised.append(label)
                trace.append(label + ".raise")
                raise ValueError("isolated subscriber")
            trace.append(label + ".return")

        def on_state(event):
            if event.new_state == "responding" and "prior" in failures:
                notify("prior")
            if event.new_state == "closed":
                notify("state")

        def on_realtime(event):
            if event.type.name == point:
                notify("normal")
            elif event.type.name == "SESSION_CLOSED":
                notify("canonical")

        session.on_state_change(on_state)
        session.on_state_change(lambda e: trace.append("state.next" if e.new_state == "closed"
                                                       else "state." + e.new_state))
        session.on_event(lambda e: notify("legacy") if e.type == "closed" else None)
        session.on_event(lambda e: trace.append("legacy." + e.type))
        session.on_realtime_event(on_realtime)
        session.on_realtime_event(lambda e: trace.append("canonical." + e.type.name))
        with ThreadPoolExecutor(2) as pool:
            turn = pool.submit(session.ask_result, "q")
            try:
                self.assertTrue(normal_in.wait(TIMEOUT))
                initial = session._callback_failure_count
                trace.append("close.begin")
                closing = pool.submit(session.close)
                self.assertTrue(close_in.wait(TIMEOUT))
                if close_first:
                    close_out.set()
                    self.assertIsNone(closing.result(timeout=TIMEOUT))
                    trace.append("close.done")
                    snapshot = session.last_close_result
                normal_out.set()
                result = turn.result(timeout=TIMEOUT)
                trace.append("turn.done")
                intermediate = session._callback_failure_count
                if not close_first:
                    close_out.set()
                    self.assertIsNone(closing.result(timeout=TIMEOUT))
                    trace.append("close.done")
                    snapshot = session.last_close_result
            finally:
                normal_out.set()
                close_out.set()

        self.assertFalse(expired)
        self.assertCountEqual(raised, failures)
        self.assertIsNotNone(snapshot)
        self.assertIs(session.last_close_result, snapshot)
        self.assertEqual(initial, int("prior" in failures))
        self.assertEqual(intermediate, len(failures) - int(not close_first and "canonical" in failures))
        self.assertEqual(session._callback_failure_count, len(failures))
        self.assertEqual([item for item in trace if item in (
            "normal", "state", "state.next", "legacy", "legacy.closed",
            "canonical", "canonical.SESSION_CLOSED")],
            ["normal", "state", "state.next", "legacy", "legacy.closed",
             "canonical", "canonical.SESSION_CLOSED"])
        self.assertFalse([item for item in trace[trace.index("close.begin"):]
                          if item.startswith(("state.", "legacy.", "canonical."))
                          and item not in ("state.next", "legacy.closed", "canonical.SESSION_CLOSED",
                                           "state.raise", "state.return", "legacy.raise",
                                           "legacy.return", "canonical.raise", "canonical.return")])
        early = point == "TURN_STARTED"
        self.assertEqual(result.outcome, "failed" if early else "completed")
        self.assertEqual(result.public_error_code, "session_closed" if early else None)
        self.assertEqual(result.text, None if early else "ok")
        self.assertEqual(snapshot.active_turn_terminalized, early)
        self.assertEqual(len(session._llm.client.payloads), int(not early))
        self.assertFalse(session._raw_history)
        self.assertFalse(session._generation_requests)
        self.assertIsNone(session._active_realtime_turn_context)
        self.assertEqual(session._state, "closed")
        hub, = [r for r in snapshot.cleanup_results if r.target.name == "CALLBACK_HUB"]
        return dict(point=point, trace=trace, raised=raised, initial=initial,
                    at_turn_end=intermediate, total=session._callback_failure_count,
                    close=snapshot.outcome.name, hub=hub.outcome.name,
                    terminalized=snapshot.active_turn_terminalized, outcome=result.outcome,
                    code=result.public_error_code, sends=len(session._llm.client.payloads))

    def _check_close(self, observation, *, failed):
        self.assertEqual((observation["close"], observation["hub"]),
                         ("CLOSED_WITH_CLEANUP_FAILURES", "FAILED") if failed
                         else ("CLOSED", "COMPLETED"))

    def test_r1_close_matrix(self):
        for point in ("RESPONSE_DELTA", "TURN_STARTED"):
            for failures in ((), ("normal",), ("canonical",)):
                with self.subTest(point=point, failures=failures):
                    self._check_close(self._close_race(point, failures),
                                      failed="canonical" in failures)

    def test_r1_close_channels(self):
        for channel in ("state", "legacy", "canonical"):
            with self.subTest(channel=channel):
                self._check_close(self._close_race("RESPONSE_DELTA", (channel,)), failed=True)

    def test_r1_mixed_and_prior_failures(self):
        self._check_close(self._close_race("RESPONSE_DELTA", ("normal", "canonical")), failed=True)
        self._check_close(self._close_race("RESPONSE_DELTA", ("prior",)), failed=False)

    def test_r1_late_normal_failure(self):
        row = self._close_race("RESPONSE_DELTA", ("normal",), close_first=True)
        self.assertLess(row["trace"].index("close.done"), row["trace"].index("normal.raise"))
        self._check_close(row, failed=False)
