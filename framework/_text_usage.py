"""Normalize reported counters from one attempt's immutable observations."""
from __future__ import annotations

from dataclasses import dataclass


_Usage = tuple[tuple[str, int | float | bool | str | None], ...]
_CHAT_FIELDS = ("prompt_tokens", "completion_tokens", "total_tokens")
_GEMINI_FIELDS = ("prompt_token_count", "candidates_token_count", "total_token_count")


@dataclass(frozen=True, slots=True)
class _TextUsage:
    input_tokens: int | None
    output_tokens: int | None
    total_tokens: int | None


def _normalize_usage(provider: str | None, observations: tuple[_Usage, ...]) -> _TextUsage | None:
    if provider in ("openai", "xai"):
        fields = _CHAT_FIELDS
    elif provider == "google":
        fields = _GEMINI_FIELDS
    else:
        return None

    # Counters are independently reported and need not add up.
    latest: dict[str, int] = {}
    for observation in observations:
        for key, value in observation:
            if key in fields and type(value) is int and value >= 0:
                latest[key] = value
    if not latest:
        return None
    return _TextUsage(*(latest.get(key) for key in fields))
