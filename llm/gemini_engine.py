import re
from typing import TYPE_CHECKING, Generator, Tuple, List

from config.calibration import MAX_TOKENS_NORMAL, LLM_TEMPERATURE
from llm.base import BaseLLM
from llm.factory import validate_generation_settings

if TYPE_CHECKING:
    from framework.text_generation_settings import TextGenerationSettings


def _initialization_error(exc):
    categories = (ValueError, ImportError, TimeoutError, ConnectionError, PermissionError,
                  InterruptedError, OSError, TypeError, RuntimeError)
    return next((cls for cls in categories if isinstance(exc, cls)), RuntimeError)


class GeminiEngine(BaseLLM):
    def __init__(
        self,
        system_instruction: str,
        model: str,
        *,
        settings: "TextGenerationSettings | None" = None,
    ):
        if settings is not None:
            validate_generation_settings("google", model, settings=settings)
        self._settings = settings

        from config.secrets import GOOGLE_API_KEY

        if not GOOGLE_API_KEY:
            raise EnvironmentError("GOOGLE_API_KEY is not defined.")

        # Keep legacy error categories without retaining SDK exceptions.
        try:
            from google import genai
            self.client = genai.Client(api_key=GOOGLE_API_KEY)
        except Exception as exc:
            category = _initialization_error(exc)
        else:
            category = None
        if category is not None:
            raise category("Unable to initialize google client")
        self.model_id = model
        self.turn_count = 0
        self.current_mood = "Normal"
        self.base_instruction = system_instruction

        self._start_new_session()
    
    @property
    def provider_name(self) -> str:
        return "google"

    @property
    def model_name(self) -> str:
        return self.model_id

    def reset_session(self) -> None:
        self.turn_count = 0
        self.current_mood = "Normal"
        self._start_new_session()

    def _start_new_session(self) -> None:
        try:
            self.chat = self.client.chats.create(
                model=self.model_id,
                config={
                    "system_instruction": self.base_instruction,
                    "temperature": LLM_TEMPERATURE,
                    "max_output_tokens": (
                        self._settings.max_output_tokens
                        if self._settings is not None
                        else MAX_TOKENS_NORMAL
                    ),
                },
            )
        except Exception as exc:
            category = _initialization_error(exc)
        else:
            return
        raise category("Unable to initialize google chat")

    def _open_raw_stream(self, text, active, snapshot):
        from framework._raw_text_history import _gemini_chat, _restoring

        instruction = getattr(self, "base_instruction", None)
        with _restoring(snapshot, instruction):
            config = {
                "system_instruction": instruction,
                "temperature": LLM_TEMPERATURE,
                "max_output_tokens": self._settings.max_output_tokens,
            }
            chat = _gemini_chat(self.client, self.model_id, config, snapshot)
        if not active():
            return ()
        return chat.send_message_stream(text)

    def ask_stream(self, text: str) -> Generator[Tuple[str, List[str]], None, None]:
        yield from self._stream_observed(text, None)

    def _stream_observed(self, text, attempt):
        self.turn_count += 1

        if self.turn_count > 10:
            self._refresh_session_with_mood()
            self.turn_count = 1

        final_input = text
        if self.turn_count == 1 and self.current_mood != "Normal":
            final_input = (
                f"(Context: Current relationship/mood is '{self.current_mood}')\n{text}"
            )

        try:
            response = self.chat.send_message_stream(final_input)
            tag_pattern = re.compile(r"\[([a-zA-Z0-9_]+)\]")
            buffer = ""

            for chunk in response:
                if attempt is not None:
                    attempt.gemini_chunk(chunk)
                text_part = chunk.text
                if attempt is not None:
                    attempt.body_part(text_part)
                if not text_part:
                    continue

                buffer += text_part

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

        except Exception:
            pass
        else:
            return
        raise RuntimeError("google failed: text generation failed")

    def _refresh_session_with_mood(self) -> None:
        try:
            mood_prompt = (
                "Summarize the current relationship atmosphere with the user "
                "in one short English sentence. "
                "Example: 'Casual and friendly' or 'Technical and focused'."
            )
            mood_res = self.chat.send_message(mood_prompt)
            self.current_mood = mood_res.text.strip()
        except Exception:
            self.current_mood = "Normal"

        self._start_new_session()


# Original dispatch targets for the facade's pre-send capability check.
_RAW_DISPATCH = (GeminiEngine, GeminiEngine.ask_stream, GeminiEngine._open_raw_stream)
