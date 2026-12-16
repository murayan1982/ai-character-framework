"""
LLM registry definitions for provider/model selection.

This module owns the static LLM catalog and route definitions.
It should not contain runtime secrets or user-specific environment values.
"""

LLM_CATALOG = {
    "gemini_fast": {
        "provider": "google",
        "model": "gemini-3.1-flash-lite",
    },
    "grok_fast": {
        "provider": "xai",
        "model": "grok-4.3",
        "reasoning_effort": "none",
    },
    "grok_reasoning": {
        "provider": "xai",
        "model": "grok-4.3",
        "reasoning_effort": "low",
    },
    "openai_fast": {
        "provider": "openai",
        "model": "gpt-6-luna",
    },
}

DEFAULT_LLM_KEYS = {"google": "gemini_fast", "xai": "grok_fast", "openai": "openai_fast"}

LLM_ROUTES = {
    "chat": {
        "primary": "gemini_fast",
        "fallback": "grok_fast",
    },
    "code": {
        "primary": "grok_fast",
        "fallback": "gemini_fast",
    },
}
