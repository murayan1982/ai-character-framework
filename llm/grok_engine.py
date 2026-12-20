import re
from typing import TYPE_CHECKING, Generator, Tuple, List

from llm.base import BaseLLM
from llm.factory import GROK_43_MODEL, validate_generation_settings, validate_reasoning_effort
from config.calibration import MAX_TOKENS_NORMAL, LLM_TEMPERATURE

if TYPE_CHECKING:
    from framework.text_generation_settings import TextGenerationSettings


class GrokEngine(BaseLLM):
    def __init__(
        self,
        system_instruction: str,
        model: str,
        *,
        settings: "TextGenerationSettings | None" = None,
        reasoning_effort: str | None = None,
    ):
        validate_reasoning_effort("xai", model, reasoning_effort)
        self._reasoning_effort = reasoning_effort
        if settings is not None:
            validate_generation_settings("xai", model, settings=settings)
        self._settings = settings

        from config.secrets import XAI_API_KEY

        if not XAI_API_KEY:
            raise EnvironmentError("XAI_API_KEY is not defined.")

        # Keep legacy error categories without retaining SDK exceptions.
        try:
            from openai import OpenAI
            self.client = OpenAI(
                api_key=XAI_API_KEY,
                base_url="https://api.x.ai/v1",
            )
        except Exception as exc:
            categories = (ValueError, ImportError, TimeoutError, ConnectionError, PermissionError,
                          InterruptedError, OSError, TypeError, RuntimeError)
            if model == GROK_43_MODEL:
                categories = (ValueError, ImportError, TimeoutError, OSError, TypeError, RuntimeError)
            category = next((cls for cls in categories if isinstance(exc, cls)), RuntimeError)
        else:
            category = None
        if category is not None:
            raise category("Unable to initialize xai client")
        self.model_id = model
        self.base_instruction = system_instruction
        self.history = [
            {"role": "system", "content": self.base_instruction}
        ]
    
    @property
    def provider_name(self) -> str:
        return "xai"

    @property
    def model_name(self) -> str:
        return self.model_id

    def reset_session(self) -> None:
        self.history = [
            {"role": "system", "content": self.base_instruction}
        ]

    def _open_raw_stream(self, text, active, snapshot):
        from framework._raw_text_history import _messages, _restoring

        instruction = getattr(self, "base_instruction", None)
        with _restoring(snapshot, instruction):
            messages = _messages(snapshot, instruction, text)
        if not active():
            return ()
        options = {}
        if self._reasoning_effort is not None:
            options["reasoning_effort"] = self._reasoning_effort
        return self.client.chat.completions.create(
            model=self.model_id, messages=messages, stream=True,
            temperature=LLM_TEMPERATURE,
            max_completion_tokens=self._settings.max_output_tokens, **options,
        )

    def ask_stream(self, text: str) -> Generator[Tuple[str, List[str]], None, None]:
        yield from self._stream_observed(text, None)

    def _stream_observed(self, text, attempt):
        self.history.append({"role": "user", "content": text})

        try:
            if self.model_id == GROK_43_MODEL:
                limit = self._settings.max_output_tokens if self._settings else MAX_TOKENS_NORMAL
                options = {"max_completion_tokens": limit}
                if self._reasoning_effort is not None:
                    options["reasoning_effort"] = self._reasoning_effort
            else:
                options = {"max_tokens": MAX_TOKENS_NORMAL}
            stream = self.client.chat.completions.create(
                model=self.model_id,
                messages=self.history,
                temperature=LLM_TEMPERATURE,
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
        raise RuntimeError("xai failed: text generation failed")


# Original dispatch targets for the facade's pre-send capability check.
_RAW_DISPATCH = (GrokEngine, GrokEngine.ask_stream, GrokEngine._open_raw_stream)
