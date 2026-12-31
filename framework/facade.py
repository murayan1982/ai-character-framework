from __future__ import annotations

import os
from collections import deque
from dataclasses import dataclass, field, replace
from pathlib import Path
from threading import RLock, get_ident
from typing import TYPE_CHECKING, Callable, Generator, Literal, Mapping

from llm.base import BaseLLM
from config.prompt_builder import build_final_system_instruction

if TYPE_CHECKING:
    from config.loader import RuntimeConfig
    from framework.session_close import SessionCloseResult
    from framework.session_compatibility import SessionCompatibilityProfile

from framework.text_generation_settings import InvalidGenerationSettings, TextGenerationSettings
from framework.version import TEXT_CHAT_API_VERSION
from framework.identity import EventSequence, GenerationId, SessionId, TurnId
from framework._text_generation_result import (
    _GenerationAttemptResult,
    _GenerationRequestContext,
    _RawRequest,
)
from framework._raw_text_history import _RestoreError, _valid_text
from framework._text_result_policy import _public_observation, _raw_result
from framework.lifecycle import RealtimePhase, TurnOutcome
from framework.realtime import (
    RealtimeErrorCode,
    RealtimeEvent,
    RealtimeEventType,
    RealtimeState,
)
from framework.realtime_event_payloads import (
    InterruptEventPayload,
    LifecycleEventPayload,
    RealtimeEventPayload,
    ResponseEventPayload,
)
from framework.output_control import InterruptOutcome, InterruptRequest, InterruptResult
from framework.public_safety import (
    PublicErrorClassification,
    classify_public_exception,
    public_mapping,
)

from framework.audio import (
    VoiceOutputRequest,
    VoiceOutputResult,
    VoiceOutputSession,
    VoiceOutputSessionInfo,
    VoiceSynthesisRequest,
    VoiceSynthesisResult,
    create_voice_output_session,
)

DEFAULT_TEXT_CHAT_PRESET = "text_chat"

# Public-facing aliases for app developers. Internal provider identifiers remain
# owned by llm.factory / registry.llm.
PROVIDER_ALIASES = {
    "gemini": "google",
    "grok": "xai",
}


class FacadeError(Exception):
    """Base exception for public facade integration errors."""


class FacadeConfigError(FacadeError):
    """Raised when facade preset or text-only configuration is invalid."""


class FacadeProviderError(FacadeError):
    """Raised when facade provider/model resolution or creation fails."""


@dataclass(frozen=True)
class TextChatSessionInfo:
    """Public, stable session information for app integrations.

    This model intentionally exposes only integration-safe metadata. Internal
    RuntimeConfig details remain private so the runtime can evolve without
    breaking application code that depends on the public facade.
    """

    preset: str
    character_name: str
    input_language_code: str
    output_language_code: str
    llm_mode: str
    provider: str | None
    model: str | None
    route_name: str | None
    api_version: str = TEXT_CHAT_API_VERSION
    session_type: str = "text_chat"
    supports_streaming: bool = True
    supports_reset: bool = True
    supports_interrupt: bool = True
    supports_events: bool = True
    supports_close: bool = True
    supports_voice_input: bool = False
    supports_voice_output: bool = False
    supports_live2d: bool = False


@dataclass(frozen=True)
class TextChatSessionEvent:
    """Public app-facing event emitted by a text chat session.

    Events are intentionally small and app-safe. They do not expose provider,
    runtime, plugin, STT/TTS, or VTS implementation objects.
    """

    type: str
    data: dict[str, object]


@dataclass(frozen=True)
class TextChatStateChange:
    """Public app-facing state transition emitted by a text chat session."""

    old_state: str
    new_state: str


@dataclass(frozen=True, slots=True)
class _TextChatRealtimeTurnContext:
    """Internal v6 correlation context for one legacy text-chat turn."""

    session_id: SessionId
    turn_id: TurnId
    generation_id: GenerationId
    input_text: str = field(repr=False)


@dataclass(slots=True, repr=False)
class _ResultCapture:
    attempt: _GenerationAttemptResult | None = None


@dataclass(slots=True, eq=False)
class _RawTurn:
    context: _TextChatRealtimeTurnContext
    request: _RawRequest
    epoch: int
    committed: bool = False
    reset_epoch: int | None = None


@dataclass(frozen=True, slots=True)
class _RawNotice:
    epoch: int
    owner: _RawTurn | None
    kind: Literal["turn", "reset", "reset_terminal", "interrupt"] = "turn"


@dataclass(slots=True)
class _RawCloseCallbacks:
    """Failures from the three notification snapshots owned by one raw close."""

    failed_count: int = 0


class TextChatSession:
    """Public text-chat session facade.

    This class is the small public entry point for developers who want to use
    the framework as a library instead of launching the interactive main loop.
    It owns one LLM instance and exposes simple text-only turn methods.
    """

    def __init__(
        self, llm: BaseLLM, info: TextChatSessionInfo, *, settings: TextGenerationSettings | None = None
    ):
        self._settings = settings if settings is not None else TextGenerationSettings()
        self._llm = llm
        self.info = info
        self._interrupt_requested = False
        self._state = "idle"
        self._event_callbacks: list[Callable[[TextChatSessionEvent], None]] = []
        self._state_change_callbacks: list[Callable[[TextChatStateChange], None]] = []
        self._session_id = SessionId.new()
        self._next_realtime_event_sequence = EventSequence.first()
        self._realtime_event_callbacks: list[Callable[[RealtimeEvent], None]] = []
        self._realtime_event_lock = RLock()
        self._generation_requests: set[_GenerationRequestContext] = set()
        self._raw_history: tuple[tuple[str, str], ...] = ()
        self._raw_epoch = 0
        self._raw_owner: _RawTurn | None = None
        self._raw_resetting = False
        self._raw_interrupt_senders: set[int] = set()
        self._active_realtime_turn_context: _TextChatRealtimeTurnContext | None = None
        self._fw_public_closed = False
        self._last_close_result: SessionCloseResult | None = None
        self._callback_failure_count = 0
        if self._settings.structured_output is not None:
            self._epoch = 0
            self._structured_owner = None
            self._notices = deque()
            self._dispatching = False

    @property
    def session_id(self) -> SessionId:
        """Return the stable v6 correlation identity for this text session."""

        return self._session_id

    def on_realtime_event(
        self,
        callback: Callable[[RealtimeEvent], None],
    ) -> Callable[[RealtimeEvent], None]:
        """Register a canonical v6 realtime-event callback and return it.

        FW-RT6-5c Control A adds the callback boundary and identity scaffold only.
        Existing ``ask()`` / ``ask_stream()`` event behavior is adopted in a later
        control so legacy app-facing events remain unchanged in this checkpoint.
        """

        if not callable(callback):
            raise TypeError("callback must be callable")
        with self._realtime_event_lock:
            if self.is_closed:
                raise RuntimeError("Text chat session is closed.")
            self._realtime_event_callbacks.append(callback)
        return callback

    def _new_realtime_turn_context(
        self,
        input_text: str,
    ) -> _TextChatRealtimeTurnContext:
        """Create one Framework-owned turn/generation correlation context."""

        return _TextChatRealtimeTurnContext(
            session_id=self._session_id,
            turn_id=TurnId.new(),
            generation_id=GenerationId.new(),
            input_text=input_text,
        )

    def _notice_current(self, notice: _RawNotice | None) -> bool:
        """Called under the session lock. Character and close use the original path."""
        if notice is None:
            return True
        if isinstance(notice, _StructuredStart):
            turn = notice.turn
            return (self._structured_owner is turn and turn.epoch == self._epoch
                    and turn.result is None and not self.is_closed)
        if self.is_closed or notice.epoch != self._raw_epoch:
            return False
        if notice.kind == "reset":
            return self._raw_resetting
        if self._raw_owner is not notice.owner:
            return False
        if notice.kind == "interrupt":
            return True
        turn = notice.owner
        if turn is None or self._active_realtime_turn_context is not turn.context:
            return False
        if notice.kind == "reset_terminal":
            return turn.committed and notice.epoch == turn.epoch + 1
        return turn.epoch == notice.epoch and (turn.committed or not turn.request.cancellation)

    def _deliver(self, callbacks, event, notice, close_callbacks=None):
        if notice is None:
            failures = self._dispatch_public_callbacks(callbacks, event)
            if close_callbacks is not None:
                close_callbacks.failed_count += failures
            return
        pending = iter(callbacks)
        while True:
            with self._realtime_event_lock:
                if not self._notice_current(notice):
                    return
                # Advancing the snapshot cursor registers exactly one start.
                # Reset/close can revoke only the unclaimed tail.
                callback = next(pending, None)
                if callback is None:
                    return
            self._dispatch_public_callbacks((callback,), event)

    def _emit_realtime_event(
        self,
        event_type: RealtimeEventType,
        *,
        state: RealtimeState,
        context: _TextChatRealtimeTurnContext | None = None,
        previous_state: RealtimeState | None = None,
        phase: RealtimePhase | None = None,
        payload: RealtimeEventPayload | None = None,
        terminal: bool | None = None,
        public_error_code: RealtimeErrorCode = RealtimeErrorCode.NONE,
        safe_message: str = "",
        retryable: bool = False,
        public_metadata: Mapping[str, object] | None = None,
        notice: _RawNotice | None = None,
        close_callbacks: _RawCloseCallbacks | None = None,
    ) -> RealtimeEvent | None:
        """Emit one sequenced canonical v6 event to compatibility callbacks."""

        if not isinstance(event_type, RealtimeEventType):
            raise TypeError("event_type must be a RealtimeEventType")
        if not isinstance(state, RealtimeState):
            raise TypeError("state must be a RealtimeState")

        with self._realtime_event_lock:
            if not self._notice_current(notice):
                return None
            sequence = self._next_realtime_event_sequence
            self._next_realtime_event_sequence = sequence.next()
            callbacks = tuple(self._realtime_event_callbacks)

        event = RealtimeEvent(
            type=event_type,
            state=state,
            previous_state=previous_state,
            session_id=self._session_id,
            turn_id=context.turn_id if context is not None else None,
            generation_id=(
                context.generation_id if context is not None else None
            ),
            sequence=sequence,
            phase=phase,
            payload=payload,
            terminal=terminal,
            public_error_code=public_error_code,
            safe_message=safe_message,
            retryable=retryable,
            public_metadata=public_metadata or {},
            boundary="text_chat",
        )
        self._deliver(callbacks, event, notice, close_callbacks)
        return event

    def _dispatch_public_callbacks(
        self,
        callbacks: tuple[Callable[[object], None], ...],
        event: object,
    ) -> int:
        """Dispatch one stable public-callback snapshot without retaining errors."""

        from framework.callback_isolation import (
            CallbackBoundary,
            dispatch_isolated_callbacks,
        )

        result = dispatch_isolated_callbacks(
            callbacks,
            event,
            boundary=CallbackBoundary.PUBLIC_CALLBACK,
        )
        if result.failed_count:
            with self._realtime_event_lock:
                self._callback_failure_count += result.failed_count
        return result.failed_count

    def on_event(
        self,
        callback: Callable[[TextChatSessionEvent], None],
    ) -> Callable[[TextChatSessionEvent], None]:
        """Register an app-facing event callback and return it.

        This callback API is separate from internal plugin hooks. It is intended
        for external apps that want to observe text session events without
        importing runtime or plugin internals.
        """
        if not callable(callback):
            raise TypeError("callback must be callable")
        with self._realtime_event_lock:
            if self.is_closed:
                raise RuntimeError("Text chat session is closed.")
            self._event_callbacks.append(callback)
        return callback

    def on_state_change(
        self,
        callback: Callable[[TextChatStateChange], None],
    ) -> Callable[[TextChatStateChange], None]:
        """Register an app-facing state change callback and return it."""
        if not callable(callback):
            raise TypeError("callback must be callable")
        with self._realtime_event_lock:
            if self.is_closed:
                raise RuntimeError("Text chat session is closed.")
            self._state_change_callbacks.append(callback)
        return callback

    def _emit_event(
        self,
        event_type: str,
        data: dict[str, object] | None = None,
        *,
        notice: _RawNotice | None = None,
        close_callbacks: _RawCloseCallbacks | None = None,
    ) -> None:
        """Emit one app-facing event to registered callbacks."""
        with self._realtime_event_lock:
            if not self._notice_current(notice):
                return
            event = TextChatSessionEvent(type=event_type, data=data or {})
            callbacks = tuple(self._event_callbacks)
        self._deliver(callbacks, event, notice, close_callbacks)

    def _set_state(
        self, new_state: str, *, notice: _RawNotice | None = None,
        close_callbacks: _RawCloseCallbacks | None = None,
    ) -> None:
        """Update the app-facing session state and notify callbacks."""
        with self._realtime_event_lock:
            if not self._notice_current(notice):
                return
            old_state = self._state
            if old_state == new_state:
                return
            self._state = new_state
            callbacks = tuple(self._state_change_callbacks)

        event = TextChatStateChange(old_state=old_state, new_state=new_state)
        self._deliver(callbacks, event, notice, close_callbacks)

    def _emit_legacy_event_from_realtime_event(
        self,
        event: RealtimeEvent | None,
        *,
        context: _TextChatRealtimeTurnContext | None = None,
        classification: PublicErrorClassification | None = None,
        notice: _RawNotice | None = None,
    ) -> None:
        """Project selected canonical events onto the stable v4/v5 facade event shape."""

        if notice is not None:
            with self._realtime_event_lock:
                if event is None or not self._notice_current(notice):
                    return

        if event.type is RealtimeEventType.RESPONSE_STARTED:
            if context is None:
                raise RuntimeError("Text chat compatibility context is required.")
            self._emit_event("response_started", {"text": context.input_text}, notice=notice)
            return

        if event.type is RealtimeEventType.RESPONSE_DELTA:
            payload = event.payload
            if not isinstance(payload, ResponseEventPayload):
                raise RuntimeError("Text chat response delta payload is invalid.")
            self._emit_event("response_chunk", {"chunk": payload.text}, notice=notice)
            return

        if event.type is RealtimeEventType.RESPONSE_COMPLETED:
            self._emit_event("response_completed", notice=notice)
            return

        if event.type is RealtimeEventType.INTERRUPT_REQUESTED:
            self._emit_event("interrupt_requested", notice=notice)
            return

        if event.type is RealtimeEventType.TURN_FAILED:
            if classification is None:
                raise RuntimeError("Text chat failure classification is required.")
            self._emit_event("error", _text_chat_error_event_data(classification), notice=notice)

    def _drain_structured(self):
        # One dispatcher owns the queue, including during callback re-entry.
        with self._realtime_event_lock:
            if self._dispatching:
                return
            self._dispatching = True
        while True:
            with self._realtime_event_lock:
                if not self._notices:
                    self._dispatching = False
                    return
                turn, action, payload = self._notices.popleft()
                if action == "start" and (turn.epoch != self._epoch or turn.result is not None):
                    turn.started.set()
                    continue
            try:
                self._structured_notice(turn, action, payload)
            finally:
                if action == "start":
                    turn.started.set()

    def _structured_notice(self, turn, action, payload):
        context = turn.context if turn is not None else None
        if action == "start":
            notice = _StructuredStart(turn)
            self._set_state("responding", notice=notice)
            self._emit_realtime_event(
                RealtimeEventType.TURN_STARTED, context=context, state=RealtimeState.THINKING, notice=notice,
                phase=RealtimePhase.THINKING, payload=LifecycleEventPayload(reason="text_chat_started"),
            )
            self._emit_realtime_event(
                RealtimeEventType.RESPONSE_STARTED, context=context, state=RealtimeState.THINKING, notice=notice,
                phase=RealtimePhase.THINKING, payload=ResponseEventPayload(text=""),
            )
            self._emit_event("response_started", notice=notice)
        elif action == "interrupt":
            self._notify_interrupt(*payload, context)
        elif action == "reset":
            self._emit_event("reset")
            self._set_state("idle")
        elif action == "close":
            self._set_state("closed")
            self._emit_event("closed")
            self._emit_realtime_event(
                RealtimeEventType.SESSION_CLOSED, state=RealtimeState.CLOSED,
                payload=LifecycleEventPayload(outcome=TurnOutcome.CLOSED, reason="session_closed"),
                public_error_code=RealtimeErrorCode.SESSION_CLOSED,
            )
            with self._realtime_event_lock:
                self._realtime_event_callbacks.clear()
                self._event_callbacks.clear()
                self._state_change_callbacks.clear()
        elif turn.result.is_completed:
            self._emit_realtime_event(
                RealtimeEventType.RESPONSE_COMPLETED, context=context, state=RealtimeState.THINKING,
                phase=RealtimePhase.THINKING, payload=ResponseEventPayload(text="", is_final=True),
            )
            self._emit_event("response_completed")
            self._emit_realtime_event(
                RealtimeEventType.TURN_COMPLETED, context=context, state=RealtimeState.COMPLETED,
                previous_state=RealtimeState.THINKING,
                payload=LifecycleEventPayload(outcome=TurnOutcome.COMPLETED, reason="text_chat_completed"),
            )
            self._set_state("idle")
        elif turn.result.is_interrupted:
            self._set_state("interrupted")
            self._emit_realtime_event(
                RealtimeEventType.TURN_INTERRUPTED, context=context, state=RealtimeState.INTERRUPTED,
                previous_state=RealtimeState.THINKING, public_error_code=RealtimeErrorCode.INTERRUPTED,
                payload=LifecycleEventPayload(outcome=TurnOutcome.INTERRUPTED, reason="interrupt_requested"),
            )
        else:
            self._set_state("error")
            self._emit_realtime_event(
                RealtimeEventType.TURN_FAILED, context=context, state=RealtimeState.FAILED,
                previous_state=RealtimeState.THINKING, public_error_code=RealtimeErrorCode.STAGE_FAILED,
                payload=LifecycleEventPayload(outcome=TurnOutcome.FAILED, reason="text_chat_failed"),
            )
            self._emit_event("error", {"public_error_code": turn.result.public_error_code or turn.result.outcome})

    def _finish_structured(self, turn, result, message=None):
        # Called under the session lock by the worker or the first invalidator.
        if turn.result is not None:
            return
        if result.is_completed:
            self._llm.history.extend((
                {"role": "user", "content": message},
                {"role": "assistant", "content": result.text},
            ))
        turn.result = replace(result, usage=turn.usage)
        self._notices.append((turn, "terminal", None))

    def _ask_structured(self, message):
        from ._structured_text import StructuredTurn, collect
        from .text_chat_result import TextChatResult, TextChatUsage

        lock = self._realtime_event_lock
        with lock:
            if self.is_closed:
                return TextChatResult.failed(public_error_code="session_closed", finish_reason="error")
            valid = type(message) is str and len(message) <= 131072 and bool(message.strip())
            if valid:
                try:
                    valid = len(message.encode("utf8")) <= 131072
                except UnicodeError:
                    valid = False
            if not valid or self._structured_owner is not None or self._dispatching:
                return TextChatResult("rejected", public_error_code="invalid_request", finish_reason="error")
            turn = StructuredTurn(self._new_realtime_turn_context(""), self._epoch)
            self._structured_owner = turn
            messages = [entry.copy() for entry in self._llm.history]
            messages.append({"role": "user", "content": message})
            self._notices.append((turn, "start", None))

        def authorize():
            with lock:
                if (self._structured_owner is not turn or turn.sent or turn.result is not None
                        or turn.epoch != self._epoch or self.is_closed):
                    return False
                turn.sent = True
                return True

        def observe(usage):
            with lock:
                if turn.result is not None:
                    return False
                if usage is not None:
                    turn.usage = TextChatUsage(usage.input_tokens, usage.output_tokens, usage.total_tokens)
                return True

        try:
            self._drain_structured()
            turn.started.wait()
            result = collect(self._llm, messages, authorize, observe)
            with lock:
                self._finish_structured(turn, result, message)
                return turn.result
        finally:
            with lock:
                if self._structured_owner is turn:
                    self._structured_owner = None
            self._drain_structured()

    def _structured_interrupt(self, request):
        from .text_chat_result import TextChatResult

        with self._realtime_event_lock:
            turn = self._structured_owner
            if (turn is None or turn.result is not None or
                    (request is not None and request.turn_id not in (None, turn.context.turn_id))):
                turn = None
            decision = self._decide_interrupt(request, turn.context if turn else None)
            if not self.is_closed:
                self._notices.append((turn, "interrupt", decision))
            if turn:
                self._finish_structured(turn, TextChatResult(
                    "interrupted", finish_reason="interrupted", public_error_code="request_cancelled"))
        self._drain_structured()
        return decision[0]

    def _structured_reset_or_close(self, closing):
        from .text_chat_result import TextChatResult
        from .session_close import (
            SessionCleanupResult, SessionCleanupTarget, SessionCloseResult,
            _runtime_close_result, build_session_close_plan,
        )

        with self._realtime_event_lock:
            if self.is_closed:
                if closing:
                    self._last_close_result = SessionCloseResult.already_closed(
                        public_metadata={"boundary": "text_chat"})
                return
            self._epoch += 1
            turn = self._structured_owner
            active = turn is not None and turn.result is None
            if active:
                self._finish_structured(turn, TextChatResult(
                    "cancelled", finish_reason="interrupted",
                    public_error_code="session_closed" if closing else "request_cancelled"))
            if closing:
                self._fw_public_closed = True
                self._llm.history.clear()
                plan = build_session_close_plan(
                    active_turn_terminal_required=active, callback_hub_close_required=True,
                    public_metadata={"boundary": "text_chat"})
                self._last_close_result = _runtime_close_result(
                    plan, observed={
                        SessionCleanupTarget.ACTIVE_TURN: (
                            SessionCleanupResult.completed(SessionCleanupTarget.ACTIVE_TURN)
                            if active else SessionCleanupResult.not_required(SessionCleanupTarget.ACTIVE_TURN)),
                        SessionCleanupTarget.CALLBACK_HUB: SessionCleanupResult.completed(
                            SessionCleanupTarget.CALLBACK_HUB),
                    }, active_turn_terminalized=active, public_metadata={"boundary": "text_chat"})
            else:
                self._llm.reset_session()
            self._notices.append((None, "close" if closing else "reset", None))
        self._drain_structured()

    def ask(self, text: str) -> str:
        """Send one text turn and return the full assistant response."""
        if _structured_requested(self):
            raise FacadeProviderError("Structured output requires ask_result")
        if _raw_requested(self):
            return _raw_text(_raw_turn(self, text))
        return "".join(self.ask_stream(text))



    @property
    def is_closed(self) -> bool:
        """Whether this public text chat session has been closed."""

        return self._fw_public_closed

    @property
    def last_close_result(self) -> SessionCloseResult | None:
        """Return the latest immutable close observation."""

        return self._last_close_result

    @property
    def compatibility_profile(self) -> SessionCompatibilityProfile:
        """Return the immutable warning-free v5 standalone profile."""

        from framework.session_compatibility import (
            StandaloneSessionKind,
            build_session_compatibility_profile,
        )

        return build_session_compatibility_profile(
            StandaloneSessionKind.TEXT_CHAT
        )

    def close(self) -> None:
        """Close the public text chat session.

        The public close boundary is intentionally idempotent. It marks the
        session as closed without exposing provider clients or private runtime
        resources to host applications. Provider-specific cleanup hooks can be
        wired behind this method in later checkpoints.
        """

        if _structured_requested(self):
            return self._structured_reset_or_close(True)
        from framework.session_close import (
            SessionCleanupResult,
            SessionCleanupTarget,
            SessionCloseResult,
            _runtime_close_result,
            build_session_close_plan,
        )

        with self._realtime_event_lock:
            if self._fw_public_closed:
                self._last_close_result = SessionCloseResult.already_closed(
                    public_metadata={"boundary": "text_chat"}
                )
                return
            context = self._active_realtime_turn_context
            terminalize = context is not None and not (
                self._raw_owner is not None and self._raw_owner.committed
            )
            plan = build_session_close_plan(
                active_turn_terminal_required=terminalize,
                callback_hub_close_required=context is not None,
                public_metadata={"boundary": "text_chat"},
            )
            self._fw_public_closed = True
            self._release_generation_requests()
            self._interrupt_requested = True
            if context is None and _raw_requested(self):
                self._state = "closed"
                self._realtime_event_callbacks.clear()
                self._event_callbacks.clear()
                self._state_change_callbacks.clear()

        callback_result = SessionCleanupResult.not_required(
            SessionCleanupTarget.CALLBACK_HUB
        )
        if context is not None:
            callback_result = SessionCleanupResult.completed(
                SessionCleanupTarget.CALLBACK_HUB
            )
            # An already admitted turn callback may finish during close.
            # Its failure belongs to the session total, not to cleanup.
            if _raw_requested(self):
                close_callbacks = _RawCloseCallbacks()
                delivery = {"close_callbacks": close_callbacks}
            else:
                close_callbacks = None
                delivery = {}
                callback_failures_before = self._callback_failure_count
            try:
                if self._state != "closed":
                    self._set_state("closed", **delivery)
                self._emit_event("closed", **delivery)
                self._emit_realtime_event(
                    RealtimeEventType.SESSION_CLOSED,
                    state=RealtimeState.CLOSED,
                    previous_state=RealtimeState.THINKING,
                    context=context,
                    payload=LifecycleEventPayload(
                        outcome=TurnOutcome.CLOSED,
                        reason="session_closed",
                    ),
                    public_error_code=RealtimeErrorCode.SESSION_CLOSED,
                    safe_message="Text chat session is closed.",
                    public_metadata={"boundary": "text_chat"},
                    **delivery,
                )
            except Exception:
                callback_result = SessionCleanupResult.failed_result(
                    SessionCleanupTarget.CALLBACK_HUB,
                    safe_message="Text chat callback cleanup failed.",
                )
            finally:
                with self._realtime_event_lock:
                    callback_failed = (
                        close_callbacks.failed_count > 0 if close_callbacks is not None
                        else self._callback_failure_count > callback_failures_before
                    )
                    self._active_realtime_turn_context = None
                    self._realtime_event_callbacks.clear()
                    self._event_callbacks.clear()
                    self._state_change_callbacks.clear()
                if callback_failed:
                    callback_result = SessionCleanupResult.failed_result(
                        SessionCleanupTarget.CALLBACK_HUB,
                        safe_message="Text chat callback cleanup failed.",
                    )
        first_result = _runtime_close_result(
            plan,
            observed={
                SessionCleanupTarget.ACTIVE_TURN: (
                    SessionCleanupResult.completed(
                        SessionCleanupTarget.ACTIVE_TURN
                    )
                    if terminalize
                    else SessionCleanupResult.not_required(
                        SessionCleanupTarget.ACTIVE_TURN
                    )
                ),
                SessionCleanupTarget.CALLBACK_HUB: callback_result,
            },
            active_turn_terminalized=terminalize,
            public_metadata={"boundary": "text_chat"},
        )
        if self._last_close_result is None:
            self._last_close_result = first_result

    def dispose(self) -> None:
        """Compatibility alias for ``close()``."""

        self.close()

    def __enter__(self) -> "TextChatSession":
        return self

    def __exit__(self, exc_type: object, exc: object, traceback: object) -> bool:
        self.close()
        return False
    def ask_result(self, message: str) -> "TextChatResult":
        """Return a provider-neutral typed result for a text chat request.

        This method is the non-breaking typed-result companion to ``ask()``.
        Existing ``ask()`` behavior is preserved for v4/v5 compatibility, while
        host apps can use ``ask_result()`` to avoid parsing raw exception strings
        or ad-hoc response shapes.
        """

        from .text_chat_result import TextChatResult

        if _structured_requested(self):
            return self._ask_structured(message)
        if getattr(self, "_fw_public_closed", False):
            return TextChatResult.failed(
                public_error_code="session_closed",
                finish_reason="error",
                safe_message="Text chat session is closed.",
                retryable=False,
                public_metadata={"boundary": "text_chat"},
            )

        if _raw_requested(self):
            return _raw_turn(self, message)
        capture = _ResultCapture()
        try:
            if _uses_standard_text_methods(self):
                response = "".join(self._character_stream(message, capture))
            else:
                response = self.ask(message)
        except Exception as exc:  # noqa: BLE001 - public boundary converts to safe result
            classification = _classify_text_chat_exception(exc)
            from .callback_isolation import criticality_for_stage, stage_failure_policy

            failure_policy = stage_failure_policy(
                criticality_for_stage("text_generation")
            )
            reason, usage = _public_observation(capture.attempt)
            return TextChatResult.failed(
                finish_reason=reason,
                usage=usage,
                public_error_code=classification.public_error_code,
                safe_message=classification.safe_message,
                retryable=classification.retryable,
                public_metadata={
                    **dict(classification.public_metadata),
                    "stage_criticality": failure_policy.criticality.value,
                    "failure_action": failure_policy.failure_action.value,
                },
            )

        text = _text_chat_response_to_text(response)
        reason, usage = _public_observation(capture.attempt)
        if text is None:
            return TextChatResult.failed(
                finish_reason=reason,
                usage=usage,
                public_error_code="empty_response",
                safe_message="Text chat returned no response text.",
                retryable=True,
                public_metadata={"boundary": "text_chat"},
            )

        return TextChatResult.completed(
            text,
            finish_reason=reason,
            usage=usage,
            public_metadata={"boundary": "text_chat"},
        )

    def ask_stream(self, text: str) -> Generator[str, None, None]:
        """Send one text turn and yield assistant response chunks."""
        if _structured_requested(self):
            raise FacadeProviderError("Structured output requires ask_result")
        if _raw_requested(self):
            yield _raw_text(_raw_turn(self, text))
            return
        yield from self._character_stream(text, None)

    def _character_stream(
        self, text: str, capture: _ResultCapture | None
    ) -> Generator[str, None, None]:
        with self._realtime_event_lock:
            if self.is_closed:
                return
            context = self._new_realtime_turn_context(text)
            request = _GenerationRequestContext(context)
            self._generation_requests.add(request)
        stream = request.stream(self._llm, text)
        try:
            yield from self._stream_turn(context, stream)
        finally:
            with self._realtime_event_lock:
                self._generation_requests.discard(request)
                request.release()
                if capture is not None:
                    capture.attempt = request.result
            stream.close()

    def _stream_turn(self, context, stream):
        self._active_realtime_turn_context = context
        self._interrupt_requested = False
        self._set_state("responding")

        self._emit_realtime_event(
            RealtimeEventType.TURN_STARTED,
            state=RealtimeState.THINKING,
            previous_state=RealtimeState.IDLE,
            phase=RealtimePhase.THINKING,
            context=context,
            payload=LifecycleEventPayload(reason="text_chat_started"),
        )
        response_started = self._emit_realtime_event(
            RealtimeEventType.RESPONSE_STARTED,
            state=RealtimeState.THINKING,
            phase=RealtimePhase.THINKING,
            context=context,
            payload=ResponseEventPayload(text="", is_final=False),
        )
        self._emit_legacy_event_from_realtime_event(
            response_started,
            context=context,
        )

        completed = False
        response_parts: list[str] = []
        delta_index = 0
        try:
            for chunk, _emotions in stream:
                if self.is_closed:
                    break
                if self._interrupt_requested:
                    self._set_state("interrupted")
                    self._emit_realtime_event(
                        RealtimeEventType.TURN_INTERRUPTED,
                        state=RealtimeState.INTERRUPTED,
                        previous_state=RealtimeState.THINKING,
                        context=context,
                        payload=LifecycleEventPayload(
                            outcome=TurnOutcome.INTERRUPTED,
                            reason="interrupt_requested",
                        ),
                        public_error_code=RealtimeErrorCode.INTERRUPTED,
                        safe_message=_TEXT_CHAT_SAFE_MESSAGES["request_cancelled"],
                        retryable=False,
                        public_metadata={"boundary": "text_chat"},
                    )
                    break
                if chunk:
                    response_parts.append(chunk)
                    response_delta = self._emit_realtime_event(
                        RealtimeEventType.RESPONSE_DELTA,
                        state=RealtimeState.THINKING,
                        phase=RealtimePhase.THINKING,
                        context=context,
                        payload=ResponseEventPayload(
                            text=chunk,
                            delta_index=delta_index,
                            is_final=False,
                        ),
                    )
                    delta_index += 1
                    self._emit_legacy_event_from_realtime_event(response_delta)
                    yield chunk
            else:
                if self.is_closed:
                    return
                completed = True
                response_completed = self._emit_realtime_event(
                    RealtimeEventType.RESPONSE_COMPLETED,
                    state=RealtimeState.THINKING,
                    phase=RealtimePhase.THINKING,
                    context=context,
                    payload=ResponseEventPayload(
                        text="".join(response_parts),
                        is_final=True,
                    ),
                )
                self._emit_legacy_event_from_realtime_event(response_completed)
                self._emit_realtime_event(
                    RealtimeEventType.TURN_COMPLETED,
                    state=RealtimeState.COMPLETED,
                    previous_state=RealtimeState.THINKING,
                    context=context,
                    payload=LifecycleEventPayload(
                        outcome=TurnOutcome.COMPLETED,
                        reason="text_chat_completed",
                    ),
                )
        except Exception as exc:
            if self.is_closed:
                raise
            self._set_state("error")
            classification = _classify_text_chat_exception(exc)
            from .callback_isolation import criticality_for_stage, stage_failure_policy

            failure_policy = stage_failure_policy(
                criticality_for_stage("text_generation")
            )
            failed = self._emit_realtime_event(
                RealtimeEventType.TURN_FAILED,
                state=RealtimeState.FAILED,
                previous_state=RealtimeState.THINKING,
                context=context,
                payload=LifecycleEventPayload(
                    outcome=TurnOutcome.FAILED,
                    reason="text_chat_failed",
                ),
                public_error_code=_text_chat_realtime_error_code(classification),
                safe_message=classification.safe_message,
                retryable=classification.retryable,
                public_metadata={
                    **dict(classification.public_metadata),
                    "text_chat_public_error_code": classification.public_error_code,
                    "stage_criticality": failure_policy.criticality.value,
                    "failure_action": failure_policy.failure_action.value,
                },
            )
            self._emit_legacy_event_from_realtime_event(
                failed,
                classification=classification,
            )
            raise
        finally:
            if self._active_realtime_turn_context is context:
                self._active_realtime_turn_context = None
            if (
                not self.is_closed
                and (completed or self._state in {"responding", "interrupted", "error"})
            ):
                self._set_state("idle")

    def _release_generation_requests(self):
        self._raw_history = ()
        self._raw_epoch += 1
        for request in self._generation_requests:
            if isinstance(request, _RawRequest):
                if self._raw_owner is None or not self._raw_owner.committed:
                    request.cancel("close" if self.is_closed else "reset")
            else:
                request.release()
        self._generation_requests.clear()

    def reset(self) -> None:
        """Reset provider-owned conversation state when supported."""
        if _structured_requested(self):
            return self._structured_reset_or_close(False)
        if _raw_requested(self):
            with self._realtime_event_lock:
                if self.is_closed or self._raw_resetting:
                    return
                self._raw_resetting = True
                owner = self._raw_owner
                if owner and not owner.committed and owner.epoch == self._raw_epoch:
                    owner.reset_epoch = owner.epoch + 1
                self._release_generation_requests()
                notice = _RawNotice(self._raw_epoch, None, "reset")
            try:
                self._llm.reset_session()
                self._emit_event("reset", notice=notice)
            finally:
                try:
                    self._set_state("idle", notice=notice)
                finally:
                    with self._realtime_event_lock:
                        self._raw_resetting = False
            return
        with self._realtime_event_lock:
            self._release_generation_requests()
        self._llm.reset_session()
        self._emit_event("reset")
        self._set_state("idle")

    def interrupt_result(
        self,
        request: InterruptRequest | None = None,
    ) -> InterruptResult:
        """Return the typed v6 outcome for one text-chat interrupt request.

        This compatibility boundary only accepts cooperative suppression of future
        delivered text chunks. It does not claim provider transport hard-cancel or
        output-queue flush support. The stable legacy ``interrupt()`` method keeps
        its historical boolean request-received contract separately.
        """

        if request is not None and not isinstance(request, InterruptRequest):
            raise TypeError("request must be an InterruptRequest or None")

        if _structured_requested(self):
            return self._structured_interrupt(request)
        if not _raw_requested(self):
            context = self._active_realtime_turn_context
            result, state, phase = self._decide_interrupt(request, context)
            self._notify_interrupt(result, state, phase, context)
            return result

        sender = get_ident()
        with self._realtime_event_lock:
            owner = self._raw_owner
            context = None
            if (owner is not None and not owner.committed and owner.epoch == self._raw_epoch
                    and owner.context is self._active_realtime_turn_context
                    and (request is None or request.turn_id in (None, owner.context.turn_id))):
                context = owner.context
            result, state, phase = self._decide_interrupt(request, context)
            if self.is_closed or sender in self._raw_interrupt_senders:
                return result
            self._raw_interrupt_senders.add(sender)
            notice = _RawNotice(self._raw_epoch, owner, "interrupt")
        try:
            self._notify_interrupt(result, state, phase, context, notice)
        finally:
            with self._realtime_event_lock:
                self._raw_interrupt_senders.discard(sender)
        return result

    def _decide_interrupt(self, request, context):
        request = request or InterruptRequest(
            turn_id=context.turn_id if context is not None else None,
        )

        if self.is_closed:
            result = InterruptResult(
                outcome=InterruptOutcome.ALREADY_CLOSED,
                scope=request.scope,
                reason=request.reason,
                turn_id=(
                    context.turn_id
                    if context is not None
                    else request.turn_id
                ),
                safe_message="Text chat session is already closed.",
                retryable=False,
                provider_cancel_supported=False,
                queue_flush_supported=False,
                public_metadata={
                    "boundary": "text_chat",
                    "reason": "session_closed",
                },
            )
            state = RealtimeState.CLOSED
            phase = None
        elif context is None:
            result = InterruptResult(
                outcome=InterruptOutcome.NO_ACTIVE_TURN,
                scope=request.scope,
                reason=request.reason,
                turn_id=request.turn_id,
                safe_message="There is no active text chat turn to interrupt.",
                retryable=False,
                provider_cancel_supported=False,
                queue_flush_supported=False,
                public_metadata={
                    "boundary": "text_chat",
                    "reason": "no_active_turn",
                },
            )
            state = RealtimeState.IDLE
            phase = RealtimePhase.IDLE
        else:
            self._interrupt_requested = True
            with self._realtime_event_lock:
                for pending in self._generation_requests:
                    if isinstance(pending, _RawRequest) and pending.turn_id == context.turn_id:
                        pending.cancel("interrupt")
            result = InterruptResult(
                outcome=InterruptOutcome.ACCEPTED,
                scope=request.scope,
                reason=request.reason,
                turn_id=context.turn_id,
                safe_message="Text chat interrupt request was accepted.",
                retryable=False,
                provider_cancel_supported=False,
                queue_flush_supported=False,
                public_metadata={
                    "boundary": "text_chat",
                    "cooperative_delivery_interrupt": True,
                },
            )
            state = RealtimeState.THINKING
            phase = RealtimePhase.THINKING

        return result, state, phase

    def _notify_interrupt(self, result, state, phase, context, notice=None):
        requested = self._emit_realtime_event(
            RealtimeEventType.INTERRUPT_REQUESTED,
            notice=notice,
            state=state,
            context=context,
            phase=phase,
            payload=InterruptEventPayload(
                scope=result.scope,
                outcome=result.outcome,
                reason=result.reason.value,
            ),
            safe_message=result.safe_message,
            retryable=result.retryable,
            public_metadata=result.public_metadata,
        )
        self._emit_legacy_event_from_realtime_event(requested, notice=notice)

    def interrupt(self) -> bool:
        """Preserve the legacy v4/v5 boolean interrupt request contract.

        The typed runtime outcome is available through ``interrupt_result()``.
        Historically this method returned ``True`` when the host request was
        received, even if there was no active turn, so that observable behavior
        remains unchanged.
        """

        self.interrupt_result()
        return True


# Keep the original functions even when callers patch the class itself.
_STANDARD_ASK_RESULT = TextChatSession.ask_result
_STANDARD_ASK = TextChatSession.ask
_STANDARD_ASK_STREAM = TextChatSession.ask_stream


@dataclass(frozen=True, slots=True)
class _StructuredStart:
    turn: object


def _structured_requested(session):
    settings = getattr(session, "_settings", None)
    return type(settings) is TextGenerationSettings and settings.structured_output is not None


def _raw_requested(session):
    # Old unbound calls and legacy fakes may not own session settings.
    try:
        settings = object.__getattribute__(session, "_settings")
    except AttributeError:
        return False
    return getattr(settings, "response_mode", None) == "raw"


def _raw_hook(session):
    import sys
    from llm.factory import (
        GROK_43_MODEL, LLM_PROVIDER_MODULES, OPENAI_LUNA_MODEL, validate_generation_settings,
    )

    if (not _uses_standard_text_methods(session) or "ask_result" in vars(session)
            or vars(TextChatSession).get("ask_result") is not _STANDARD_ASK_RESULT):
        return None
    settings, info, engine = session._settings, session.info, session._llm
    if (type(settings) is not TextGenerationSettings or settings.response_mode != "raw"
            or type(info) is not TextChatSessionInfo or info.llm_mode != "direct_provider"
            or info.route_name is not None):
        return None
    known = {
        "openai": (OPENAI_LUNA_MODEL,),
        "xai": (GROK_43_MODEL,),
        "google": ("gemini-3.1-flash-lite", "gemini-3.1-flash-lite-preview"),
    }
    provider, model = info.provider, info.model
    if type(provider) is not str or type(model) is not str or model not in known.get(provider, ()):
        return None
    validate_generation_settings(provider, model, settings=settings)
    # Check the already loaded implementation, never import a provider to probe it.
    module, name = LLM_PROVIDER_MODULES[provider]
    impl = sys.modules.get(module)
    cls, stream, hook = impl._RAW_DISPATCH
    if (type(engine) is not cls or getattr(impl, name) is not cls
            or cls.__getattribute__ is not object.__getattribute__
            or "ask_stream" in vars(engine) or "_open_raw_stream" in vars(engine)
            or cls.ask_stream is not stream or cls._open_raw_stream is not hook
            or engine.provider_name != provider or engine.model_name != model
            or engine._settings is not settings):
        return None
    return hook


def _raw_text(result):
    if result.is_completed:
        return result.text
    code = result.public_error_code or "provider_request_failed"
    raise FacadeProviderError(_TEXT_CHAT_SAFE_MESSAGES.get(code, "Text chat request failed."))


def _classify_raw_exception(exc):
    if isinstance(exc, _RestoreError):
        return PublicErrorClassification(
            "unsupported_capability", _TEXT_CHAT_SAFE_MESSAGES["unsupported_capability"]
        )
    return _classify_text_chat_exception(exc)


def _raw_turn(session, text):
    from .text_chat_result import TextChatResult

    if object.__getattribute__(session, "_fw_public_closed"):
        return _raw_result(None, body=None, body_received=False, closed=True)
    try:
        hook = _raw_hook(session)
    except Exception:
        hook = None
    if hook is None:
        return TextChatResult.failed(
            public_error_code="unsupported_capability", finish_reason="error",
            safe_message=_TEXT_CHAT_SAFE_MESSAGES["unsupported_capability"],
        )

    with session._realtime_event_lock:
        if session.is_closed:
            return _raw_result(None, body=None, body_received=False, closed=True)
        if session._active_realtime_turn_context is not None or session._raw_resetting:
            return TextChatResult.failed(public_error_code="invalid_request", finish_reason="error")
        if not _valid_text(text):
            return TextChatResult.failed(
                public_error_code="invalid_request", finish_reason="error",
                safe_message=_TEXT_CHAT_SAFE_MESSAGES["invalid_request"],
            )
        context = session._new_realtime_turn_context(text)
        request = _RawRequest(context)
        snapshot = session._raw_history
        epoch = session._raw_epoch
        turn = _RawTurn(context, request, epoch)
        notice = _RawNotice(epoch, turn)
        session._raw_owner = turn
        session._generation_requests.add(request)
        session._active_realtime_turn_context = context
        session._interrupt_requested = False

    try:
        session._set_state("responding", notice=notice)
        if not request.cancellation:
            session._emit_realtime_event(
                RealtimeEventType.TURN_STARTED, state=RealtimeState.THINKING,
                previous_state=RealtimeState.IDLE, phase=RealtimePhase.THINKING,
                context=context, payload=LifecycleEventPayload(reason="text_chat_started"),
                notice=notice,
            )
        if not request.cancellation:
            started = session._emit_realtime_event(
                RealtimeEventType.RESPONSE_STARTED, state=RealtimeState.THINKING,
                notice=notice,
                phase=RealtimePhase.THINKING, context=context,
                payload=ResponseEventPayload(text="", is_final=False),
            )
            if not request.cancellation:
                session._emit_legacy_event_from_realtime_event(started, context=context, notice=notice)

        done = request.execute(session._llm, hook, text, _classify_raw_exception, snapshot)
        with session._realtime_event_lock, request._lock:
            cancellation = request.cancellation or done.cancellation
            current = (cancellation is None and session._raw_epoch == epoch
                       and session._raw_owner is turn
                       and session._raw_history is snapshot
                       and request in session._generation_requests
                       and session._active_realtime_turn_context is context)
            result = _raw_result(
                done.attempt, body=done.attempt.body if done.attempt else None,
                body_received=done.body_received, incomplete=done.incomplete or not current,
                failure=done.failure, closed=session.is_closed or cancellation == "close",
                interrupted=cancellation == "interrupt", reset=cancellation == "reset",
            )
            if result.is_completed:
                session._raw_history = snapshot + ((text, result.text),)
            turn.committed = True
        del snapshot
        if not session.is_closed:
            _notify_raw(session, turn, result)
        return result
    finally:
        # Keep ownership through idle delivery, including reentrant callbacks.
        try:
            session._set_state("idle", notice=notice)
        finally:
            with session._realtime_event_lock, request._lock:
                if not request._released:
                    request.release()
                session._generation_requests.discard(request)
                if session._raw_owner is turn:
                    session._raw_owner = None
                if session._active_realtime_turn_context is context:
                    session._active_realtime_turn_context = None


def _notify_raw(session, turn, result):
    context = turn.context
    notice = _RawNotice(turn.epoch, turn)
    emit = session._emit_realtime_event
    legacy = session._emit_legacy_event_from_realtime_event
    if result.is_completed:
        for kind, final in ((RealtimeEventType.RESPONSE_DELTA, False),
                            (RealtimeEventType.RESPONSE_COMPLETED, True)):
            if session.is_closed:
                return
            event = emit(
                kind, state=RealtimeState.THINKING, phase=RealtimePhase.THINKING,
                notice=notice,
                context=context, payload=ResponseEventPayload(
                    text=result.text, delta_index=None if final else 0, is_final=final,
                ),
            )
            if not session.is_closed:
                legacy(event, notice=notice)
        if not session.is_closed:
            emit(
                RealtimeEventType.TURN_COMPLETED, state=RealtimeState.COMPLETED,
                notice=notice,
                previous_state=RealtimeState.THINKING, context=context,
                payload=LifecycleEventPayload(outcome=TurnOutcome.COMPLETED,
                                              reason="text_chat_completed"),
            )
    elif result.is_interrupted:
        session._set_state("interrupted", notice=notice)
        # Only the first reset that cancelled an uncommitted turn can
        # authorize its interruption terminal in the following epoch.
        with session._realtime_event_lock:
            if turn.reset_epoch is not None:
                notice = _RawNotice(turn.reset_epoch, turn, "reset_terminal")
        emit(
            RealtimeEventType.TURN_INTERRUPTED, state=RealtimeState.INTERRUPTED,
            notice=notice,
            previous_state=RealtimeState.THINKING, context=context,
            payload=LifecycleEventPayload(outcome=TurnOutcome.INTERRUPTED,
                                          reason="request_cancelled"),
            public_error_code=RealtimeErrorCode.INTERRUPTED,
            safe_message=_TEXT_CHAT_SAFE_MESSAGES["request_cancelled"],
        )
    else:
        session._set_state("error", notice=notice)
        code = result.public_error_code or "provider_request_failed"
        classification = PublicErrorClassification(
            code, _TEXT_CHAT_SAFE_MESSAGES.get(code, "Text chat request failed."),
            retryable=result.retryable,
        )
        rejected = result.outcome in ("rejected", "blocked")
        event = emit(
            RealtimeEventType.TURN_FAILED, state=RealtimeState.FAILED,
            notice=notice,
            previous_state=RealtimeState.THINKING, context=context,
            payload=LifecycleEventPayload(outcome=TurnOutcome.FAILED, reason="text_chat_failed"),
            public_error_code=(RealtimeErrorCode.REJECTED if rejected else
                               _text_chat_realtime_error_code(classification)),
            safe_message=classification.safe_message, retryable=result.retryable,
        )
        if not session.is_closed:
            legacy(event, classification=classification, notice=notice)


def _uses_standard_text_methods(session: object) -> bool:
    if type(session) is not TextChatSession:
        return False
    # Dynamic lookup can replace either method without changing its dictionary entry.
    if TextChatSession.__getattribute__ is not object.__getattribute__:
        return False
    return (
        "ask" not in vars(session)
        and "ask_stream" not in vars(session)
        and vars(TextChatSession).get("ask") is _STANDARD_ASK
        and vars(TextChatSession).get("ask_stream") is _STANDARD_ASK_STREAM
    )


def _resolve_preset_name(preset: str | None) -> str:
    """Resolve facade preset priority: explicit argument -> .env -> default."""
    if preset:
        return preset

    try:
        from dotenv import load_dotenv
    except ImportError:
        pass
    else:
        load_dotenv()

    return os.getenv("APP_PRESET", DEFAULT_TEXT_CHAT_PRESET)


def _is_text_only_config(config: "RuntimeConfig") -> bool:
    """Return whether a RuntimeConfig is compatible with the text facade."""
    return (
        not config.input_voice_enabled
        and not config.output_voice_enabled
        and not config.vts_enabled
        and config.tts_provider == "none"
    )


def _validate_text_only_config(config: "RuntimeConfig") -> None:
    """Reject presets that would require runtime systems outside the facade."""
    if _is_text_only_config(config):
        return

    raise FacadeConfigError(
        "create_text_chat_session() currently supports text-only presets only. "
        "Use a text-only preset such as 'text_chat', or launch main.py for full runtime features."
    )


def _facade_language_code(code: object, default: str) -> str:
    """Match the runtime language fallback without logging preset values."""
    from config.loader import SUPPORTED_LANGUAGE_CODES

    normalized = str(code).strip().lower()
    return normalized if normalized in SUPPORTED_LANGUAGE_CODES else default


def _load_facade_config(
    preset: str | None,
    character_name: str | None,
    *,
    project_root: str | Path | None = None,
) -> "RuntimeConfig":
    """Build RuntimeConfig for the public facade without starting the runtime loop.

    Boundary rules:
    - explicit function arguments override preset / environment defaults
    - APP_PRESET is used only when preset is not passed
    - character_name overrides the character selected by the preset
    - only text-only presets are accepted by the public text-chat facade
    """
    from config.loader import (
        RuntimeConfig,
        load_character_data,
        load_preset_file,
    )

    preset_name = _resolve_preset_name(preset)

    preset_error = None
    try:
        preset_data = load_preset_file(
            preset_name,
            project_root=project_root,
        )
    except FileNotFoundError:
        # Preserve the legacy missing-preset message without echoing the name.
        preset_error = "Facade preset not found: 'missing'. "
    except (OSError, ValueError):
        preset_error = "Unable to load facade preset. "
    if preset_error is not None:
        raise FacadeConfigError(
            preset_error + "Pass an existing text-only preset name, such as 'text_chat'."
        )

    resolved_character_name = character_name or preset_data.get(
        "character_name",
        preset_data.get("character", "default"),
    )

    try:
        character_data = load_character_data(
            resolved_character_name,
            project_root=project_root,
        )
    except (OSError, ValueError):
        character_data = None
    if character_data is None:
        raise FacadeConfigError(
            "Facade character not found. "
            "Pass an existing character name or update the selected preset."
        )

    config = RuntimeConfig(
        app_preset=preset_name,
        input_language_code=_facade_language_code(
            preset_data.get("input_language_code", "ja"),
            default="ja",
        ),
        output_language_code=_facade_language_code(
            preset_data.get("output_language_code", "ja"),
            default="en",
        ),
        input_voice_enabled=bool(preset_data.get("input_voice_enabled", False)),
        output_voice_enabled=bool(preset_data.get("output_voice_enabled", False)),
        vts_enabled=bool(preset_data.get("vts_enabled", False)),
        tts_provider=preset_data.get("tts_provider", "none"),
        allow_text_fallback_during_stt=bool(
            preset_data.get("allow_text_fallback_during_stt", False)
        ),
        emotion_enabled=bool(preset_data.get("emotion_enabled", False)),
        vts_emotion_enabled=bool(preset_data.get("vts_emotion_enabled", False)),
        character_name=resolved_character_name,
        character_profile=character_data.profile,
        system_prompt=character_data.system_prompt,
        vts_hotkeys=character_data.vts_hotkeys,
    )

    _validate_text_only_config(config)
    return config


def _build_system_instruction(config: "RuntimeConfig") -> str:
    """Build the same final system instruction used by the runtime layer."""
    return build_final_system_instruction(config)


def _resolve_catalog_llm(llm_name: str) -> tuple[str, str, str | None]:
    from llm.factory import resolve_catalog_entry
    from registry.llm import LLM_CATALOG

    try:
        return resolve_catalog_entry(llm_name, LLM_CATALOG)
    except ValueError:
        pass
    raise FacadeProviderError("Invalid LLM catalog entry")


def _normalize_provider(provider: str) -> str:
    """Normalize public provider aliases to internal provider identifiers."""
    normalized = provider.strip().lower()
    return PROVIDER_ALIASES.get(normalized, normalized)


def _resolve_provider_candidate(provider: str, model: str | None) -> tuple[str, str, str | None]:
    from registry.llm import DEFAULT_LLM_KEYS
    from llm.factory import default_catalog_key, get_supported_llm_providers

    resolved_provider = _normalize_provider(provider)
    supported_providers = get_supported_llm_providers()

    if resolved_provider not in supported_providers:
        public_aliases = sorted(PROVIDER_ALIASES.keys())
        raise FacadeProviderError(
            "Unsupported facade provider. "
            f"Supported providers: {sorted(supported_providers)}. "
            f"Aliases: {public_aliases}."
        )

    if model:
        return resolved_provider, model, None
    try:
        key = default_catalog_key(resolved_provider, DEFAULT_LLM_KEYS)
    except ValueError:
        key = None
    if key is None:
        raise FacadeProviderError("Invalid default LLM role")
    candidate = _resolve_catalog_llm(key)
    if candidate[0] != resolved_provider:
        raise FacadeProviderError("Mismatched default LLM provider")
    return candidate


def _resolve_provider_model(provider: str, model: str | None) -> tuple[str, str]:
    resolved, model_id, _ = _resolve_provider_candidate(provider, model)
    return resolved, model_id


def _build_text_chat_info(
    config: "RuntimeConfig",
    provider: str | None,
    model: str | None,
) -> TextChatSessionInfo:
    """Build the public session info model without exposing RuntimeConfig."""
    if provider:
        resolved_provider, resolved_model = _resolve_provider_model(
            provider=provider,
            model=model,
        )
        return TextChatSessionInfo(
            preset=config.app_preset,
            character_name=config.character_name,
            input_language_code=config.input_language_code,
            output_language_code=config.output_language_code,
            llm_mode="direct_provider",
            provider=resolved_provider,
            model=resolved_model,
            route_name=None,
        )

    return TextChatSessionInfo(
        preset=config.app_preset,
        character_name=config.character_name,
        input_language_code=config.input_language_code,
        output_language_code=config.output_language_code,
        llm_mode="default_route",
        provider=None,
        model=None,
        route_name="chat",
    )


def _build_text_chat_llm(
    system_instruction: str,
    info: TextChatSessionInfo,
    *,
    settings: TextGenerationSettings,
    reasoning_effort: str | None = None,
) -> BaseLLM:
    from llm.factory import create_llm, requires_generation_support, validate_generation_settings

    if info.provider and info.model:
        candidates = [(info.provider, info.model, reasoning_effort)]
    else:
        from registry.llm import LLM_ROUTES

        route = LLM_ROUTES["chat"]
        candidates = [_resolve_catalog_llm(route[key]) for key in ("primary", "fallback")]

    # Keep the original three arguments for legacy factories.
    options = {}
    extended = requires_generation_support(settings)
    if extended:
        # Check the entire route before loading even the primary engine.
        try:
            for provider, model, _ in candidates:
                validate_generation_settings(provider, model, settings=settings)
        except ValueError:
            settings = None
        if settings is None:
            raise FacadeProviderError("Unsupported text generation settings")
        options["settings"] = settings
    try:
        engines = [
            create_llm(
                provider=provider, system_instruction=system_instruction, model=model, **options,
                **({"reasoning_effort": effort} if effort is not None else {}),
            )
            for provider, model, effort in candidates
        ]
    except Exception as exc:
        if not extended and not isinstance(exc, ValueError):
            raise
        engines = None
    if engines is None:
        raise FacadeProviderError("Unable to configure text generation")

    if len(engines) == 1:
        return engines[0]

    from llm.fallback_llm import FallbackLLM

    return FallbackLLM(*engines)


def create_text_chat_session(
    preset: str | None = None,
    character_name: str | None = None,
    provider: str | None = None,
    model: str | None = None,
    *,
    project_root: str | Path | None = None,
    max_output_tokens: int | None = None,
    response_mode: Literal["character", "raw"] = "character",
    structured_output: dict[str, object] | None = None,
) -> TextChatSession:
    """Create a text-only chat session without starting the app runtime loop.

    Args:
        preset: Optional text-only preset name. When omitted, APP_PRESET is used
            if available, otherwise 'text_chat' is used.
        character_name: Optional character override. When omitted, the character
            configured by the selected preset is used.
        provider: Required for raw mode. In character mode, omission selects
            the default chat route with fallback.
        model: Defaults to the selected provider's default entry. Character
            mode ignores this argument when provider is omitted.
        project_root: Optional compatibility root for preset and character
            resources. Provider configuration is not resolved from this path.
        max_output_tokens: Explicit output limit. None keeps the legacy default.
        response_mode: Explicit limits require support on every candidate.
            Raw mode requires an enabled direct model (currently disabled)
            and never automatically retries or switches providers in the
            framework. SDK retry policies are independent.
        structured_output: Optional name and schema for explicit OpenAI Luna.
            Use ask_result only. Strict output disables retries and fallback.
    """
    try:
        settings = TextGenerationSettings(
            max_output_tokens=max_output_tokens, response_mode=response_mode
        )
    except InvalidGenerationSettings:
        settings = None
    if settings is None:
        raise FacadeConfigError("Invalid text generation settings")

    if structured_output is not None:
        from ._structured_schema import InvalidSchema, check_options, freeze_schema

        try:
            check_options(structured_output)
            if any(value is not None and type(value) is not str for value in (provider, model)):
                raise InvalidSchema("Invalid structured output settings")
            if ((provider, model) != ("openai", "gpt-6-luna") or response_mode != "character"
                    or settings.max_output_tokens > 128000):
                raise FacadeProviderError("Unsupported structured output settings")
            settings = TextGenerationSettings(
                max_output_tokens=max_output_tokens, structured_output=freeze_schema(structured_output))
        except InvalidSchema:
            raise FacadeConfigError("Invalid structured output settings") from None

    config = _load_facade_config(
        preset=preset,
        character_name=character_name,
        project_root=project_root,
    )
    system_instruction = _build_system_instruction(config)
    if settings.response_mode == "raw" and not provider:
        raise FacadeProviderError("Unsupported text generation settings")

    # Keep role-specific settings separate from public session metadata.
    effort = None
    if provider and not model:
        provider, model, effort = _resolve_provider_candidate(provider, model)
    info = _build_text_chat_info(
        config=config,
        provider=provider,
        model=model,
    )
    llm = _build_text_chat_llm(
        system_instruction=system_instruction,
        info=info,
        settings=settings,
        reasoning_effort=effort,
    )
    return TextChatSession(llm, info, settings=settings)

def _text_chat_response_to_text(response: object) -> str | None:
    """Convert known public-ish text response shapes into plain text."""

    if response is None:
        return None
    if isinstance(response, str):
        text = response.strip()
        return text or None

    for attr_name in ("text", "message", "content"):
        value = getattr(response, attr_name, None)
        if isinstance(value, str):
            text = value.strip()
            if text:
                return text

    text = str(response).strip()
    if not text or text == "None":
        return None
    return text

_TEXT_CHAT_SAFE_MESSAGES = {
    "configuration_missing": "Text chat configuration is missing or invalid.",
    "authentication_required": "Text chat provider authentication is required.",
    "rate_limited": "Text chat provider rate limit was reached.",
    "request_cancelled": "Text chat request was cancelled or interrupted.",
    "timeout": "Text chat request timed out.",
    "unsupported_capability": "Text chat capability is not supported by this session.",
    "session_closed": "Text chat session is closed.",
    "invalid_request": "Text chat request is invalid.",
    "provider_request_failed": "Text chat provider request failed.",
    "provider_unavailable": "Text chat provider is unavailable.",
    "unknown_error": "Text chat request failed.",
}


def _classify_text_chat_exception(exc: Exception) -> PublicErrorClassification:
    """Classify one text-chat exception without exposing raw exception material."""

    if isinstance(exc, FacadeConfigError):
        return PublicErrorClassification(
            public_error_code="configuration_missing",
            safe_message=_TEXT_CHAT_SAFE_MESSAGES["configuration_missing"],
            retryable=False,
            public_metadata={
                "boundary": "text_chat",
                "error_category": "configuration",
            },
        )

    if isinstance(exc, FacadeProviderError):
        return PublicErrorClassification(
            public_error_code="provider_request_failed",
            safe_message=_TEXT_CHAT_SAFE_MESSAGES["provider_request_failed"],
            retryable=True,
            public_metadata={
                "boundary": "text_chat",
                "error_category": "provider_request",
            },
        )

    base = classify_public_exception(
        exc,
        fallback_error_code="provider_request_failed",
        fallback_safe_message=_TEXT_CHAT_SAFE_MESSAGES["provider_request_failed"],
        fallback_retryable=True,
    )
    code = base.public_error_code
    return PublicErrorClassification(
        public_error_code=code,
        safe_message=_TEXT_CHAT_SAFE_MESSAGES.get(
            code,
            _TEXT_CHAT_SAFE_MESSAGES["unknown_error"],
        ),
        retryable=base.retryable,
        public_metadata={
            "boundary": "text_chat",
            **dict(base.public_metadata),
        },
    )


def _text_chat_realtime_error_code(
    classification: PublicErrorClassification,
) -> RealtimeErrorCode:
    """Map the stable text-chat classifier onto the existing v6 error vocabulary."""

    return {
        "configuration_missing": RealtimeErrorCode.CONFIGURATION_MISSING,
        "session_closed": RealtimeErrorCode.SESSION_CLOSED,
        "invalid_request": RealtimeErrorCode.INVALID_REQUEST,
        "unsupported_capability": RealtimeErrorCode.UNSUPPORTED,
        "provider_unavailable": RealtimeErrorCode.UNAVAILABLE,
        "request_cancelled": RealtimeErrorCode.CANCELLED,
    }.get(classification.public_error_code, RealtimeErrorCode.PROVIDER_ERROR)


def _text_chat_error_event_data(
    classification: PublicErrorClassification,
) -> dict[str, object]:
    """Return the stable public TextChat error-event payload."""

    metadata = public_mapping(classification.public_metadata)
    return {
        "public_error_code": classification.public_error_code,
        "safe_message": classification.safe_message,
        "retryable": classification.retryable,
        "public_metadata": dict(metadata),
    }


def _text_chat_exception_to_public_error_code(exc: Exception) -> str:
    """Compatibility helper backed by the common safe classifier."""

    return _classify_text_chat_exception(exc).public_error_code


def _text_chat_exception_is_retryable(exc: Exception) -> bool:
    """Compatibility helper backed by the common safe classifier."""

    return _classify_text_chat_exception(exc).retryable


def _text_chat_exception_to_safe_message(exc: Exception) -> str:
    """Compatibility helper backed by the common safe classifier."""

    return _classify_text_chat_exception(exc).safe_message
