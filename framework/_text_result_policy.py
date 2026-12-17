"""Pure result conversion. The raw decision table is not a public execution path."""
from __future__ import annotations

from typing import get_args

from ._text_generation_result import _GenerationAttemptResult
from .public_safety import PublicErrorClassification
from .text_chat_result import (
    TextChatFinishReason,
    TextChatPublicErrorCode,
    TextChatResult,
    TextChatUsage,
)


def _public_observation(
    attempt: _GenerationAttemptResult | None,
) -> tuple[TextChatFinishReason, TextChatUsage | None]:
    if attempt is None:
        return "unknown", None
    usage = attempt.usage
    if usage is None:
        return attempt.finish_reason, None
    return attempt.finish_reason, TextChatUsage(
        input_tokens=usage.input_tokens,
        output_tokens=usage.output_tokens,
        total_tokens=usage.total_tokens,
    )


def _raw_result(
    attempt: _GenerationAttemptResult | None,
    *,
    body: str | None,
    body_received: bool,
    closed: bool = False,
    interrupted: bool = False,
    reset: bool = False,
    incomplete: bool = False,
    failure: PublicErrorClassification | None = None,
) -> TextChatResult:
    """Decide from a final attempt and explicit lifecycle facts, without side effects.

    body_received remains true if the caller discarded a partial buffer.
    A failed attempt can also represent a failure before the first chunk.
    """
    reason, usage = _public_observation(attempt)
    if closed:
        return TextChatResult.failed(public_error_code="session_closed", finish_reason="error",
                                     usage=usage)
    if interrupted or reset:
        return TextChatResult("interrupted", public_error_code="request_cancelled",
                              retryable=False, finish_reason="interrupted", usage=usage)

    if failure is not None or incomplete or attempt is None or attempt.state != "completed":
        code = failure.public_error_code if failure is not None else None
        classified = code in get_args(TextChatPublicErrorCode)
        received = body_received or bool(body) or bool(attempt and attempt.body)
        # A failed attempt reports "error" but retains the provider's terminal evidence.
        terminal = attempt is not None and attempt.provider_finish_reason in (
            "refused", "content_filter", "length"
        )
        retryable = bool(
            classified and failure and failure.retryable and not received and not incomplete
            and not terminal and not (attempt and attempt.state == "cancelled")
        )
        return TextChatResult.failed(
            public_error_code=code if classified else "provider_request_failed",
            finish_reason="error", usage=usage, retryable=retryable,
        )

    if reason == "content_filter":
        return TextChatResult("blocked", finish_reason=reason, usage=usage)
    if reason == "refused":
        return TextChatResult("rejected", finish_reason=reason, usage=usage)
    if reason != "stop":
        return TextChatResult.failed(
            public_error_code="provider_request_failed",
            finish_reason="length" if reason == "length" else "unknown",
            usage=usage,
        )
    if not body or not body.strip():
        return TextChatResult.failed(public_error_code="empty_response", finish_reason="stop",
                                     usage=usage)
    return TextChatResult.completed(body, finish_reason="stop", usage=usage)
