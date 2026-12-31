from typing import TYPE_CHECKING, NamedTuple

if TYPE_CHECKING:
    from framework.text_generation_settings import TextGenerationSettings


OPENAI_LUNA_MODEL = "gpt-6-luna"
GROK_43_MODEL = "grok-4.3"

LLM_PROVIDER_MODULES = {
    "google": ("llm.gemini_engine", "GeminiEngine"),
    "xai": ("llm.grok_engine", "GrokEngine"),
    "openai": ("llm.openai_engine", "OpenAIEngine"),
}


def get_supported_llm_providers() -> set[str]:
    return set(LLM_PROVIDER_MODULES.keys())


def _load_engine_class(provider: str):
    provider_config = LLM_PROVIDER_MODULES.get(provider)
    if provider_config is None:
        raise ValueError(
            f"Unsupported LLM provider: {provider}. "
            f"Supported providers: {sorted(get_supported_llm_providers())}"
        )

    module_name, class_name = provider_config

    try:
        module = __import__(module_name, fromlist=[class_name])
        return getattr(module, class_name)
    except ImportError as e:
        raise ImportError(
            f"Failed to import LLM provider '{provider}' from {module_name}."
        ) from e
    except AttributeError as e:
        raise ImportError(
            f"LLM provider class '{class_name}' was not found in {module_name}."
        ) from e


class GenerationCapabilities(NamedTuple):
    supported_max: int | None = None
    raw: bool = False


def _generation_capabilities(provider: str, model: str) -> GenerationCapabilities:
    if provider == "openai" and model == OPENAI_LUNA_MODEL:
        return GenerationCapabilities(supported_max=128000, raw=False)
    if provider == "google" and model in ("gemini-3.1-flash-lite", "gemini-3.1-flash-lite-preview"):
        return GenerationCapabilities(supported_max=65536, raw=False)
    if provider == "xai" and model == GROK_43_MODEL:
        # Provisional framework limit, not a service maximum.
        return GenerationCapabilities(supported_max=128000, raw=False)
    return GenerationCapabilities()


def requires_generation_support(settings: "TextGenerationSettings") -> bool:
    return (settings.max_output_tokens_explicit or settings.response_mode == "raw"
            or settings.structured_output is not None)


def validate_generation_settings(
    provider: str, model: str, *, settings: "TextGenerationSettings"
) -> None:
    from framework.text_generation_settings import (
        TextGenerationSettings,
        UnsupportedGenerationLimit,
        validate_output_limit,
    )

    if type(settings) is not TextGenerationSettings:
        raise TypeError("Expected TextGenerationSettings")
    if not requires_generation_support(settings):
        return

    if settings.structured_output is not None and (provider, model) != ("openai", OPENAI_LUNA_MODEL):
        raise UnsupportedGenerationLimit("Unsupported structured output route")
    capabilities = _generation_capabilities(provider, model)
    if settings.max_output_tokens_explicit:
        if capabilities.supported_max is None:
            raise UnsupportedGenerationLimit("Explicit output limits are unsupported")
        validate_output_limit(settings, supported_max=capabilities.supported_max)
    if settings.response_mode == "raw" and not capabilities.raw:
        raise ValueError("Raw responses are unsupported")


def validate_reasoning_effort(provider: str, model: str, effort: str | None) -> None:
    if effort is not None and (
        provider != "xai" or model != GROK_43_MODEL
        or type(effort) is not str or effort not in ("none", "low")
    ):
        raise ValueError("Unsupported reasoning effort")


# These role contracts must not be inferred from the registry being checked.
_REQUIRED_DEFAULTS = {"google": "gemini_fast", "xai": "grok_fast", "openai": "openai_fast"}
_ROLE_PROVIDERS = {key: provider for provider, key in _REQUIRED_DEFAULTS.items()}
_ROLE_PROVIDERS["grok_reasoning"] = "xai"


def default_catalog_key(provider: str, defaults: dict) -> str:
    if not isinstance(defaults, dict):
        raise ValueError("Invalid default LLM mapping")
    key = defaults.get(provider)
    if not isinstance(key, str) or not key.strip() or key != _REQUIRED_DEFAULTS.get(provider, key):
        raise ValueError("Invalid default LLM role")
    return key


def validate_default_entries(defaults: dict, catalog: dict) -> None:
    if not isinstance(defaults, dict) or not _REQUIRED_DEFAULTS.keys() <= defaults.keys():
        raise ValueError("Missing default LLM provider")
    for provider in defaults:
        key = default_catalog_key(provider, defaults)
        if resolve_catalog_entry(key, catalog)[0] != provider:
            raise ValueError("Mismatched default LLM provider")


def resolve_catalog_entry(name: str, catalog: dict) -> tuple[str, str, str | None]:
    entry = catalog.get(name)
    if not isinstance(entry, dict):
        raise ValueError("Missing or invalid LLM catalog entry")
    provider, model = entry.get("provider"), entry.get("model")
    if not isinstance(provider, str) or provider not in LLM_PROVIDER_MODULES:
        raise ValueError("Invalid catalog provider")
    if not isinstance(model, str) or not model.strip():
        raise ValueError("Invalid catalog model")
    if provider != _ROLE_PROVIDERS.get(name, provider):
        raise ValueError("Mismatched catalog provider")
    effort = entry.get("reasoning_effort")
    if "reasoning_effort" in entry and effort is None:
        raise ValueError("Invalid catalog reasoning effort")
    validate_reasoning_effort(provider, model, effort)
    if model == GROK_43_MODEL and name in ("grok_fast", "grok_reasoning"):
        if effort != ("none" if name == "grok_fast" else "low"):
            raise ValueError("Invalid Grok role")
    return provider, model, effort


def create_llm(
    provider: str,
    system_instruction: str,
    model: str,
    *,
    settings: "TextGenerationSettings | None" = None,
    reasoning_effort: str | None = None,
):
    validate_reasoning_effort(provider, model, reasoning_effort)
    options = {}
    if reasoning_effort is not None:
        options["reasoning_effort"] = reasoning_effort
    if settings is not None:
        validate_generation_settings(provider, model, settings=settings)
        if requires_generation_support(settings):
            options["settings"] = settings
    engine_cls = _load_engine_class(provider)
    return engine_cls(system_instruction=system_instruction, model=model, **options)
