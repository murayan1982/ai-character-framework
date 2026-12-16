"""Internal per-session text generation settings, independent of provider selection."""

from dataclasses import dataclass
from typing import Literal

from config.calibration import MAX_TOKENS_NORMAL


class InvalidGenerationSettings(ValueError):
    """Invalid caller input."""


class UnsupportedGenerationLimit(ValueError):
    """A resolved capability cannot satisfy the requested limit."""


@dataclass(frozen=True, slots=True, init=False)
class TextGenerationSettings:
    max_output_tokens: int
    max_output_tokens_explicit: bool
    response_mode: Literal["character", "raw"]

    def __init__(
        self,
        *,
        max_output_tokens: int | None = None,
        response_mode: Literal["character", "raw"] = "character",
    ) -> None:
        if max_output_tokens is not None and (
            type(max_output_tokens) is not int or max_output_tokens < 1
        ):
            raise InvalidGenerationSettings("max_output_tokens must be a positive int or None")
        if type(response_mode) is not str or response_mode not in ("character", "raw"):
            raise InvalidGenerationSettings("response_mode must be character or raw")

        limit = MAX_TOKENS_NORMAL if max_output_tokens is None else max_output_tokens
        object.__setattr__(self, "max_output_tokens", limit)
        object.__setattr__(self, "max_output_tokens_explicit", max_output_tokens is not None)
        object.__setattr__(self, "response_mode", response_mode)


def validate_output_limit(settings: TextGenerationSettings, *, supported_max: int) -> None:
    """Check an explicit request against one resolved candidate without clamping."""
    if type(supported_max) is not int or supported_max < 1:
        raise UnsupportedGenerationLimit("Expected a resolved positive output limit")
    if settings.max_output_tokens_explicit and settings.max_output_tokens > supported_max:
        raise UnsupportedGenerationLimit("Requested output limit exceeds supported maximum")
