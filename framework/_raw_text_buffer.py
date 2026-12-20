"""A raw attempt owns its UTF-8 bytes until completion or cancellation."""


class _InvalidBody(Exception):
    """Malformed provider data or a local body limit violation."""


_LIMIT = 16 * 1024 * 1024
_BLOCK = 16384


class _RawTextBuffer:
    def __init__(self):
        self._data = bytearray()
        self.body_received = False
        self.overflow = False
        self._released = False

    def append(self, text):
        if self._released:
            return
        if type(text) is not str:
            self.discard()
            raise _InvalidBody
        if not text:
            return
        self.body_received = True
        remaining = _LIMIT - len(self._data)
        try:
            if len(text) <= remaining:
                if len(text) <= _BLOCK:
                    block = text.encode("utf-8")
                    if len(block) <= remaining:
                        self._data.extend(block)
                        return
                else:
                    # Validate the entire chunk before committing any of its bytes.
                    for offset in range(0, len(text), _BLOCK):
                        remaining -= len(text[offset:offset + _BLOCK].encode("utf-8"))
                        if remaining < 0:
                            break
                    else:
                        for offset in range(0, len(text), _BLOCK):
                            self._data.extend(text[offset:offset + _BLOCK].encode("utf-8"))
                        return
        except UnicodeEncodeError:
            self.discard()
            raise _InvalidBody from None
        self.overflow = True
        self.discard()
        raise _InvalidBody

    def discard(self):
        self._released = True
        self._data.clear()

    def take(self):
        try:
            return self._data.decode("utf-8")
        finally:
            self.discard()
