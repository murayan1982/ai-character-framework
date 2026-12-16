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
    if provider == "google" and model == "gemini-3.1-flash-lite-preview":
        return GenerationCapabilities(supported_max=65536, raw=False)
    if provider == "xai" and model == GROK_43_MODEL:
        # Provisional framework limit, not a service maximum.
        return GenerationCapabilities(supported_max=128000, raw=False)
    return GenerationCapabilities()


def requires_generation_support(settings: "TextGenerationSettings") -> bool:
    return settings.max_output_tokens_explicit or settings.response_mode == "raw"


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

    capabilities = _generation_capabilities(provider, model)
    if settings.max_output_tokens_explicit:
        if capabilities.supported_max is None:
            raise UnsupportedGenerationLimit("Explicit output limits are unsupported")
        validate_output_limit(settings, supported_max=capabilities.supported_max)
    if settings.response_mode == "raw" and not capabilities.raw:
        raise ValueError("Raw responses are unsupported")


def create_llm(
    provider: str,
    system_instruction: str,
    model: str,
    *,
    settings: "TextGenerationSettings | None" = None,
):
    if settings is not None:
        validate_generation_settings(provider, model, settings=settings)
    if settings is not None and requires_generation_support(settings):
        engine_cls = _load_engine_class(provider)
        return engine_cls(system_instruction=system_instruction, model=model, settings=settings)
    engine_cls = _load_engine_class(provider)
    return engine_cls(
        system_instruction=system_instruction,
        model=model,
    )
