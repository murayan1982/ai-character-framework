from typing import Generator, Tuple, List
from llm.base import BaseLLM
from config.defaults import DEBUG, DEBUG_FALLBACK


def _candidate_stream(source):
    iterator = iter(source)
    for item in iterator:
        try:
            yield item
        except GeneratorExit:
            # Close the active candidate without treating cleanup as generation failure.
            try:
                close = getattr(iterator, "close", None)
                if close is not None:
                    close()
            except Exception:
                pass
            raise


class FallbackLLM(BaseLLM):
    def __init__(self, primary: BaseLLM, fallback: BaseLLM):
        self.primary = primary
        self.fallback = fallback

    @property
    def provider_name(self) -> str:
        return f"{self.primary.provider_name}->{self.fallback.provider_name}"

    @property
    def model_name(self) -> str:
        return f"{self.primary.model_name}->{self.fallback.model_name}"

    def reset_session(self) -> None:
        self.primary.reset_session()
        self.fallback.reset_session()

    def ask_stream(self, text: str) -> Generator[Tuple[str, List[str]], None, None]:
        yield from self._stream_request(text, None)

    def _stream_request(self, text, request):
        def run(engine):
            if request is None:
                return _candidate_stream(engine.ask_stream(text))
            return request.run(engine, text, legacy_stream=_candidate_stream)

        try:
            yield from run(self.primary)
        except Exception as e:
            if DEBUG and DEBUG_FALLBACK:
                print(f"\n[Fallback triggered] {self.primary.provider_name} -> {self.fallback.provider_name}")
                print(f"[Fallback reason] {e}")
            yield from run(self.fallback)