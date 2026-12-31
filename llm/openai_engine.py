import re
from typing import TYPE_CHECKING, Generator, Tuple, List

from config.calibration import LLM_TEMPERATURE, MAX_TOKENS_NORMAL
from llm.base import BaseLLM
from llm.factory import OPENAI_LUNA_MODEL, validate_generation_settings

if TYPE_CHECKING:
    from framework.text_generation_settings import TextGenerationSettings


class OpenAIEngine(BaseLLM):
    def __init__(
        self,
        system_instruction: str,
        model: str,
        *,
        settings: "TextGenerationSettings | None" = None,
    ):
        if settings is not None:
            validate_generation_settings("openai", model, settings=settings)
        self._settings = settings

        from config.secrets import OPENAI_API_KEY

        if not OPENAI_API_KEY:
            raise EnvironmentError("OPENAI_API_KEY is not defined.")

        # Keep legacy error categories without retaining SDK exceptions.
        try:
            from openai import OpenAI
            if settings is not None and settings.structured_output is not None:
                self.client = OpenAI(api_key=OPENAI_API_KEY, max_retries=0)
            else:
                self.client = OpenAI(api_key=OPENAI_API_KEY)
        except Exception as exc:
            categories = (ValueError, ImportError, TimeoutError, ConnectionError, PermissionError,
                          InterruptedError, OSError, TypeError, RuntimeError)
            category = next((cls for cls in categories if isinstance(exc, cls)), RuntimeError)
        else:
            category = None
        if category is not None:
            raise category("Unable to initialize openai client")
        self.model_id = model
        self.base_instruction = system_instruction
        self.history = [
            {"role": "system", "content": self.base_instruction}
        ]

    @property
    def provider_name(self) -> str:
        return "openai"

    @property
    def model_name(self) -> str:
        return self.model_id

    def reset_session(self) -> None:
        self.history = [
            {"role": "system", "content": self.base_instruction}
        ]

    def _open_structured_stream(self, messages, authorize):
        import json

        settings = self._settings
        if settings is None or settings.structured_output is None:
            raise ValueError("Structured output is not configured")
        validate_generation_settings("openai", self.model_id, settings=settings)
        spec = json.loads(settings.structured_output)
        options = dict(
            model=self.model_id, messages=messages, stream=True, reasoning_effort="none",
            max_completion_tokens=settings.max_output_tokens,
            response_format={"type": "json_schema", "json_schema": {**spec, "strict": True}},
            stream_options={"include_usage": True},
        )
        create = self.client.chat.completions.create
        if authorize():
            return create(**options)
        return None

    def _open_raw_stream(self, text, active, snapshot):
        from framework._raw_text_history import _messages, _restoring

        instruction = getattr(self, "base_instruction", None)
        with _restoring(snapshot, instruction):
            messages = _messages(snapshot, instruction, text)
        if not active():
            return ()

        return self.client.chat.completions.create(
            model=self.model_id, messages=messages, stream=True,
            reasoning_effort="none", max_completion_tokens=self._settings.max_output_tokens,
        )

    def ask_stream(self, text: str) -> Generator[Tuple[str, List[str]], None, None]:
        yield from self._stream_observed(text, None)

    def _stream_observed(self, text, attempt):
        self.history.append({"role": "user", "content": text})

        try:
            if self.model_id == OPENAI_LUNA_MODEL:
                options = {
                    "reasoning_effort": "none",
                    "max_completion_tokens": (
                        self._settings.max_output_tokens if self._settings is not None
                        else MAX_TOKENS_NORMAL
                    ),
                }
            else:
                options = {"temperature": LLM_TEMPERATURE, "max_tokens": MAX_TOKENS_NORMAL}
            stream = self.client.chat.completions.create(
                model=self.model_id,
                messages=self.history,
                stream=True,
                **options,
            )

            tag_pattern = re.compile(r"\[([a-zA-Z0-9_]+)\]")
            full_response = ""
            buffer = ""

            for chunk in stream:
                if attempt is not None and not chunk.choices:
                    # Observe usage without bypassing the legacy first-choice requirement.
                    attempt.chat_chunk(chunk, None, None)
                choice = chunk.choices[0]
                payload = choice.delta if attempt is None else attempt.chat_delta(chunk, choice)
                delta = payload.content
                if attempt is not None:
                    attempt.body_part(delta)
                if not delta:
                    continue

                full_response += delta
                buffer += delta

                if "[" in buffer:
                    if "]" in buffer:
                        emotions = tag_pattern.findall(buffer)
                        clean_text = tag_pattern.sub("", buffer)
                        yield clean_text, emotions
                        buffer = ""
                    elif len(buffer) > 100:
                        yield buffer, []
                        buffer = ""
                else:
                    yield buffer, []
                    buffer = ""

            if buffer:
                emotions = tag_pattern.findall(buffer)
                clean_text = tag_pattern.sub("", buffer)
                yield clean_text, emotions

            self.history.append({"role": "assistant", "content": full_response})

        except Exception:
            pass
        else:
            return
        raise RuntimeError("openai failed: text generation failed")


# Original dispatch targets for the facade's pre-send capability check.
_RAW_DISPATCH = (OpenAIEngine, OpenAIEngine.ask_stream, OpenAIEngine._open_raw_stream)
