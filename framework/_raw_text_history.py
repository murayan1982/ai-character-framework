"""Validate committed raw pairs and build disposable provider inputs."""

from contextlib import contextmanager


class _RestoreError(Exception):
    pass


def _valid_text(value):
    if type(value) is not str:
        return False
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return True


@contextmanager
def _restoring(history, instruction):
    try:
        if type(history) is not tuple or not _valid_text(instruction):
            raise _RestoreError
        for pair in history:
            if (type(pair) is not tuple or len(pair) != 2
                    or not all(_valid_text(value) for value in pair)
                    or not pair[1] or pair[1].isspace()):
                raise _RestoreError
        yield
        return
    except Exception:
        pass
    raise _RestoreError


def _messages(history, instruction, text):
    messages = [{"role": "system", "content": instruction}]
    for user, assistant in history:
        messages.append({"role": "user", "content": user})
        messages.append({"role": "assistant", "content": assistant})
    messages.append({"role": "user", "content": text})
    return messages


def _gemini_entries(history):
    for user, assistant in history:
        yield "user", user
        yield "model", assistant


def _gemini_chat(client, model, config, history):
    if not history:
        return client.chats.create(model=model, config=config)

    from google.genai import types

    contents = [
        types.Content(role=role, parts=[types.Part(text=value)])
        for role, value in _gemini_entries(history)
    ]
    chat = client.chats.create(model=model, config=config, history=contents)
    restored = chat.get_history(curated=True)
    if type(restored) is not list or len(restored) != 2 * len(history):
        raise _RestoreError
    for content, (role, value) in zip(restored, _gemini_entries(history), strict=True):
        if (type(content) is not types.Content or type(content.role) is not str
                or content.role != role or type(content.parts) is not list
                or len(content.parts) != 1):
            raise _RestoreError
        part = content.parts[0]
        if (type(part) is not types.Part or type(part.text) is not str or part.text != value
                or any(field != "text" and data is not None for field, data in vars(part).items())):
            raise _RestoreError
    return chat
