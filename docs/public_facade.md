# Public Facade

The public facade is the stable entry point for using AI Character Framework as a library.

It is designed for application code that wants to call the framework directly without launching `main.py` or the full interactive runtime loop.

Current text chat API:

```python
from framework import create_text_chat_session

session = create_text_chat_session(
    preset="text_chat",
    character_name="default",
)

print(session.info)

response = session.ask("こんにちは。短く返して。")
print(response)
```

Current voice output boundary:

```python
from framework import VoiceOutputRequest, create_voice_output_session

voice_session = create_voice_output_session()
result = voice_session.create_output(
    VoiceOutputRequest(
        text="今日は少し早めに休むとよさそうです。",
        voice_profile_id="gentle_mina_default",
        requested_audio_format="mp3",
        utterance_purpose="daily_advice",
        language_code="ja",
    )
)

print(result.request_state)
print(result.audio_ready)
```

## Scope

`create_text_chat_session()` is intentionally text-only.

It does not launch:

- `main.py`
- the runtime loop
- STT
- TTS
- VTube Studio / Live2D control

Use `main.py` or the preset run scripts for full runtime features such as voice input and VTS integration.

v5.0.0 adds a separate public voice output boundary through `create_voice_output_session()`. That boundary lets host apps request TTS output without importing `tts.voice_engine` or passing provider-specific secrets. It is not the full realtime voice runtime loop.

## Current text chat contract

This section describes the v6.2.0 candidate and Text Chat API 4.2.
The latest published release is v6.1.1. The dated records
below retain their original release context. The [canonical manifest](v600_root_public_api_manifest.json)
lists 127 root exports, including 112 provider-neutral names and 15 lazy
compatibility names. Importing the root leaves provider SDKs, secrets and
external runtime components unloaded. Explicit access resolves the lazy names.

Each list retains its own order. The SHA-256 input is each name followed by LF,
encoded as UTF-8 in the listed order. Wildcard order is non-contractual.

| List | SHA-256 |
| --- | --- |
| `V6_ROOT_PUBLIC_EXPORTS` and manifest | `4b0c5a17621879fac7bb9f82c85f1bb722ce36a46e534be1179b6ae3e985dbf0` |
| `__all__` and `PUBLIC_API_NAMES` | `493469bad44a9aadf5a8c1698af53abb727d1975ae1a4e5272de4f8600ad037f` |

New text compatibility profiles use 4.2. Restoring a saved text profile with
4.0 or 4.1 preserves that value. Other text versions are rejected.

### Session settings

```python
def create_text_chat_session(
    preset=None, character_name=None, provider=None, model=None,
    *, project_root=None, max_output_tokens=None, response_mode="character",
    structured_output=None,
) -> TextChatSession: ...
```

The first four arguments still accept positional calls. `project_root` locates
preset and character resources. Provider configuration and credentials use
their own resolution path. With no provider, character mode ignores even an
explicit model and selects the `chat` route (Gemini primary, Grok fallback).
A direct provider with no model selects the corresponding default below.

| Provider | Default model | Explicit output limit |
| --- | --- | --- |
| openai | gpt-6-luna | 128,000 |
| google (gemini) | gemini-3.1-flash-lite | 65,536, also for gemini-3.1-flash-lite-preview |
| xai (grok) | grok-4.3 | 128,000, provisional FW limit |

Luna uses reasoning effort `none`. The default Grok role `grok_fast` uses
`none` and the internal `grok_reasoning` role uses `low`. The factory has no
`reasoning_effort` argument. An explicit legacy model remains explicit.

Omission or `None` keeps the legacy 1,000-token limit. Explicit values must
be positive integers, excluding bool. Even an explicit 1,000 triggers capability
checks. Every candidate must support the limit before any engine is created.
The route therefore allows at most 65,536. Unsupported values are rejected
without clamping. Check support before setting limits on older or unknown models.
These FW bounds give no guarantee of service support, available tokens,
reasoning consumption, generated length or cost.

Only the exact strings `character` and `raw` are valid mode names. Invalid
settings raise `FacadeConfigError` and unsupported capabilities raise
`FacadeProviderError`. See [factory validation](../framework/facade.py),
[settings](../framework/text_generation_settings.py), [capabilities](../llm/factory.py)
and [catalog](../registry/llm.py).

### Structured output

Pass a keyword-only dict with exactly `name` and `schema`. The name must contain
1–64 ASCII letters, digits, underscores or hyphens. The factory validates and
snapshots the schema before creating the SDK client. Omission or `None` retains
the ordinary conversation path.

~~~python
from framework import create_text_chat_session

schema = {
    "type": "object",
    "properties": {"values": {"type": "array", "items": {"type": "integer"},
                              "minItems": 1, "maxItems": 3}},
    "required": ["values"],
    "additionalProperties": False,
}
with create_text_chat_session(
    provider="openai", model="gpt-6-luna", max_output_tokens=256,
    structured_output={"name": "sample_values", "schema": schema},
) as session:
    result = session.ask_result("Return a JSON array of values containing 1.")
    if result.is_completed:
        original = result.text
~~~

Only the exact provider and model above with character mode are accepted.
The limit is 1–128000, default 1000. Invalid settings raise `FacadeConfigError`;
unsupported routes, raw mode and excessive output limits raise
`FacadeProviderError`. The FW sets strict JSON Schema, requests usage and
disables SDK retries. There is no fallback, automatic regeneration or arbitrary
SDK argument forwarding.

Use closed objects with all properties required and `additionalProperties: false`.
The root must be an object. Use arrays with a single items schema, string,
integer or boolean, scalar enums, nested anyOf and local `#/$defs/name`
references. Use alternative closed objects to represent omitted fields.
Only bounded ASCII prefix patterns with an optional bounded character class
are supported. Unsupported keywords and unsafe cycles are rejected.
FW limits include 512 properties, 64 definitions, 256 enum entries, 10 levels
per definition, reference distance 8, 4096 schema nodes and 65536 validation
work units. Response limits are 131072 UTF-8 bytes, depth 16 and 8192 value
nodes. Local validation checks syntax and the supported schema subset.
Applications remain responsible for business rules.

Only `ask_result` generates structured text. `ask` raises `FacadeProviderError`
immediately and `ask_stream` raises it on first iteration. Neither sends a
request. A successful result preserves the concatenated content, including
whitespace and bracketed text. A single stop, clean stream termination and
release, valid JSON and a matching schema are required. Refusal, filtering,
tool calls, truncation, malformed data and cancellation cannot deliver partial
text. Usage-only chunks do not establish completion. Unknown counters stay
unknown. The session commits a user/assistant pair only on success.

### Text results and events

`ask(text)` returns a string, `ask_stream(text)` yields text chunks and
`ask_result(text)` returns a `TextChatResult`. Character mode keeps its
text-based success rule and existing fallback behavior. A usable reply can
be completed with `length` or `unknown`. A finish reason records evidence
about the final attempt. It does not replace the public outcome.

The six positional fields remain `outcome`, `text`, `public_error_code`,
`safe_message`, `retryable` and `public_metadata`. The keyword-only additions
are `finish_reason` (default `unknown`) and `usage` (default `None`).
`completed`, `failed` and `interrupted` retain their existing calls. The
additions are excluded from equality, repr and hashing. Hashability still
depends on the original values. Dataclass fields and asdict now expose eight
entries.

The root still exports `TextChatResult`. Import `TextChatUsage` and
`TextChatFinishReason` from `framework.text_chat_result`. Reasons are
`stop`, `length`, `refused`, `content_filter`, `interrupted`, `error` and
`unknown`. Attempt state and provider evidence are evaluated separately.
Refusal, filtering, conflicting evidence and tool-only output cannot establish
a normal stop.

Usage retains the last valid observation for each of `input_tokens`,
`output_tokens` and `total_tokens` from the final attempt alone. Zero is
valid. Missing values, negative values, bool and other non-integers become
`None`. If all are missing, `usage` is `None`. The framework neither sums
cumulative reports nor adds reasoning twice, estimates missing totals or
combines fallback attempts and costs. Unknown usage stays unknown.

Standard engines use classified public errors and fixed safe diagnostics.
Character calls to external LLMs preserve exception identity for `ask` and
`ask_stream`. Result and error notifications follow the existing session
lifecycle. Interrupt requests are cooperative. `retryable` describes the
failure and grants no automatic resend. Third-party logs, physical disconnection
and billing termination are outside the guarantee. See [results](../framework/text_chat_result.py),
[finish evidence](../framework/_text_finish_reason.py) and [usage](../framework/_text_usage.py).

### Public raw capability and internal design

**Public raw is DISABLED.** The normal factory rejects raw before generation
for all three providers. Public enablement and version changes require separate
approval.

The following rules describe the internal design verified offline. Live raw
behavior remains untested. A direct provider is required. There are zero or
one FW attempts, with no automatic resend, provider switch or downgrade to
character. SDK retries are separate. This places no bound on HTTP or billing
counts.

The framework holds the complete unprocessed UTF-8 body up to 16 MiB
(16,777,216 bytes). This limits body size only. Publication requires a normal
stop, nonblank text, natural termination, release and committed history.
Oversize, failed and interrupted attempts contribute no body. Streaming
yields the entire successful text once and no text on non-success. Only
successful history is committed. Reset and close isolate prior history.
Gemini performs no additional summary.

A nonblank stop can complete. Length gives `failed`, refusal gives `rejected`
and content filtering gives `blocked`. Unknown termination, exceptions and
incomplete output give `failed`. Interrupt or reset gives `interrupted`.
Close gives the public error code `session_closed`. See the [result policy](../framework/_text_result_policy.py)
and the 4d and 6b records in the [task list](v610_tasklist.md) for competing conditions.

## Public API

### `create_text_chat_session()`

Creates a `TextChatSession` without starting the full runtime loop.

```python
from framework import create_text_chat_session

session = create_text_chat_session()
```

Optional preset and character arguments:

```python
session = create_text_chat_session(
    preset="text_chat",
    character_name="default",
)
```

`preset` must point to a text-only compatible preset.

As of v2.4.0, the facade also accepts direct provider/model selection:

```python
session = create_text_chat_session(
    provider="openai",
    model="gpt-6-luna",
)
```

Arguments:

- `preset`: optional text-only preset name. When omitted, `APP_PRESET` is used if available; otherwise `text_chat` is used.
- `character_name`: optional character override. When omitted, the character configured by the selected preset is used.
- `provider`: optional direct LLM provider override. When omitted, the facade uses the default chat route with fallback.
- `model`: optional model override for the selected provider. Ignored when `provider` is omitted.

Supported public provider names include:

- `openai`
- `gemini`
- `grok`

`gemini` and `grok` are public aliases. Internally, provider definitions are still owned by `llm.factory` and `registry/llm.py`.

If `provider` is passed without `model`, the facade resolves the default model from `registry/llm.py`.


### `create_voice_output_session()`

Creates a provider-neutral `VoiceOutputSession` for app-facing TTS requests without starting the full runtime loop.

```python
from framework import VoiceOutputRequest, create_voice_output_session

session = create_voice_output_session(
    default_voice_profile_id="gentle_mina_default",
)

request = VoiceOutputRequest(
    text="今日は少し早めに休むとよさそうです。",
    voice_profile_id="gentle_mina_default",
    requested_audio_format="mp3",
    utterance_purpose="daily_advice",
    language_code="ja",
)

result = session.create_output(request)
```

Host apps should pass only framework-level voice output intent:

- `text`
- `voice_profile_id`
- `requested_audio_format`
- `utterance_purpose`
- `language_code`

FW owns and hides provider selection, provider voice IDs, API keys, model IDs, provider SDK calls, temporary audio files, and provider-specific parameters.

Without real provider configuration, `create_output()` returns a safe public result such as `request_state="unavailable"` with `audio_ready=False`. When a supported provider is configured but the real provider execution guard is closed, it returns `request_state="skipped"` with no audio handoff. These are expected mock-safe behaviors and should not be treated as accepted real TTS evidence.

For a DRC-style host app example, run:

```powershell
python examples/app_voice_output_integration.py
```

Use `--real-tts` only for an explicit configured real run. Even then, the app example does not accept provider voice IDs, API keys, model IDs, or provider-specific settings; those stay FW-side.

Before a configured real run, verify the opt-in and execution guard boundaries:

```powershell
python scripts/smoke_voice_output_real_tts_opt_in_boundary.py
python scripts/smoke_voice_output_real_provider_execution_guard.py
python scripts/smoke_voice_output_v500_release_readiness.py
```

The opt-in boundary check confirms that real TTS is explicit, provider selection is FW-owned, provider details remain hidden, and unavailable mock-safe output is not treated as real evidence. The execution guard check confirms that a configured provider still cannot import provider SDKs, call provider APIs, or write artifacts unless `FRAMEWORK_VOICE_OUTPUT_ALLOW_PROVIDER_EXECUTION=1` is set for an explicit real run. The release readiness check confirms that v5.0.0 is a mock-safe public boundary release and does not complete DRC real Web audio evidence. See `voice_output_real_tts_opt_in_checklist.md`, `voice_output_real_provider_execution_guard.md`, and `voice_output_v500_release_readiness_checklist.md` for the full checklists.

Voice output results use an app-facing artifact handoff contract:

- `audio_ready=False` means the host app must not try to play audio.
- `audio_url` is reserved for FW-hosted or FW-signed Web audio URLs.
- `audio_artifact_ref` is an opaque FW-owned artifact reference.
- generated audio should expose exactly one of `audio_url` or `audio_artifact_ref`.

### v6.1.1 standalone artifact access

An open VoiceOutputSession can read and delete the opaque VoiceArtifactRef it
delivered. Use the same session for both operations. A shared storage directory
does not share ownership. The registered ID is authoritative; reconstructed
references with that ID work, but supplied metadata cannot change the record.
A URL is a separate handoff and is not an artifact reference.

* open_artifact(artifact: VoiceArtifactRef) returns a single-use context
  manager. Entry checks the session, type, ownership and file identity.
  Its binary stream supports read, read1, readinto, readinto1, readline,
  readlines, peek, iteration, seek, tell, readable, seekable, writable,
  isatty, flush, close, mode and closed. The stream is read-only. The raw
  file, buffer, name and descriptor are private. detach, fileno, write,
  writelines and truncate raise UnsupportedOperation.
* Each reader has its own cursor. Manual close and context exit invalidate
  the stream. The reservation lasts until context exit, even after manual
  close. Reading after invalidation raises ValueError. A reader admitted
  before session close may finish. A context merely created before close
  cannot enter later.
* delete_artifact(artifact: VoiceArtifactRef) returns True only for a
  successful removal. It returns False for an active reader, another
  deletion, an unknown, foreign, missing, replaced or deleted artifact,
  and removal failure. Retry an ordinary failure while the session is open.
  Unconfirmed handle release prevents deletion.
* Entry and deletion reject closed sessions with RuntimeError and wrong
  types with TypeError, in that order. Entry raises FileNotFoundError for
  unavailable references and OSError for I/O or unverified identity.
  FW-generated errors omit internal paths and provider data.

Finish reading and explicitly delete before closing. Close is idempotent and
does not wait for synthesis or erase delivered files. An undelivered artifact
from a request overtaken by close is recovered by FW; the result has no audio.
See voice_output_artifact_result_contract.md for recovery and deployment limits.

The helper properties `audio_handoff_kind`, `has_audio_handoff`, and `is_generated` let app code inspect the handoff without parsing provider details. See `voice_output_artifact_result_contract.md` and run:

```powershell
python scripts/smoke_voice_output_artifact_result_contract.py
```


### `TextChatSession.info`

`TextChatSession.info` exposes stable, app-safe metadata about the created text
chat session.

```python
session = create_text_chat_session(provider="openai", model="gpt-6-luna")

print(session.info.provider)
print(session.info.model)
print(session.info.output_language_code)
```

The info object is a `TextChatSessionInfo` instance with 18 fields.

Fields:

- `preset`: selected text-only preset name
- `character_name`: selected character name
- `input_language_code`: input language code
- `output_language_code`: output language code
- `llm_mode`: either `default_route` or `direct_provider`
- `provider`: resolved provider in direct provider mode, otherwise `None`
- `model`: resolved model in direct provider mode, otherwise `None`
- `route_name`: `chat` in default route mode, otherwise `None`
- `api_version`: public facade API version
- `session_type`: session type, currently `text_chat`
- `supports_streaming`: whether `ask_stream()` is part of this facade
- `supports_reset`: whether `reset()` is part of this facade
- `supports_interrupt`: whether `interrupt()` is part of this facade
- `supports_events`: whether app-facing event callbacks are part of this facade
- `supports_close`: whether `close()` is part of this facade
- `supports_voice_input`: whether voice input is part of this facade
- `supports_voice_output`: whether voice output is part of this facade
- `supports_live2d`: whether Live2D control is part of this facade

`TextChatSession.info` intentionally does not expose internal `RuntimeConfig`.

In default route mode, internal primary/fallback provider details are not exposed.
This keeps application code independent from the framework's internal routing and
fallback configuration.

In direct provider mode, `provider` and `model` expose the resolved provider/model
pair requested by application code.

### `TextChatSession.ask(text)`

Sends one text turn and returns the full assistant response as a string.

```python
response = session.ask("Hello. Please answer briefly.")
print(response)
```

### `TextChatSession.ask_stream(text)`

Sends one text turn and yields response chunks.

```python
for chunk in session.ask_stream("Hello. Please answer briefly."):
    print(chunk, end="")
```

This is a minimal streaming facade. Provider-specific emotion metadata is intentionally hidden from the public text API for now.

For an app-oriented streaming example, run:

```powershell
python examples/app_streaming_text_chat.py --provider openai --model gpt-6-luna --message "こんにちは。1文で短く返して。"
```

The example prints chunks as they arrive and keeps the app code limited to public
`framework` imports.

### `TextChatSession.reset()`

Resets provider-owned conversation state when the underlying provider supports it.

```python
session.reset()
```

Stateless providers may treat this as a no-op.

### `TextChatSession.interrupt()`

Requests interruption of the current app-facing text session operation.

```python
accepted = session.interrupt()
```

In v4.0.0, `interrupt()` is a limited public boundary for app integration.

It allows app code to request interruption through a stable public method. Text
sessions may stop yielding future response chunks after the interrupt request is
observed.

This does not guarantee provider-level cancellation of an active LLM request,
TTS queue cancellation, or realtime voice barge-in.

`session.info.supports_interrupt` means that this stable public method is
available. It does not mean hard cancellation is supported.

### `TextChatSession.on_event(callback)`

Registers an app-facing event callback for the text session.

```python
def handle_event(event):
    print(event.type)
    print(event.data)

session.on_event(handle_event)
```

App-facing events are intended for external application code. They are separate
from internal plugin hooks and do not expose runtime, provider, STT/TTS, VTS, or
plugin manager objects.

Current text session events include:

- `response_started`
- `response_chunk`
- `response_completed`
- `reset`
- `interrupt_requested`
- `error`

### `TextChatSession.on_state_change(callback)`

Registers an app-facing state change callback for the text session.

```python
def handle_state_change(event):
    print(event.old_state)
    print(event.new_state)

session.on_state_change(handle_state_change)
```

Current text session states include:

- `idle`
- `responding`
- `interrupted`
- `error`

For a small app-facing example, run:

```powershell
python examples/app_state_events.py --provider openai --model gpt-6-luna
```

## Public errors

The facade exposes public error classes so application code can catch framework integration errors at a clear boundary.

```python
from framework import FacadeError, create_text_chat_session

try:
    session = create_text_chat_session(provider="openai", model="gpt-6-luna")
    print(session.ask("Hello."))
except FacadeError as e:
    print(f"Framework integration error: {e}")
```

Public info classes:

- `TextChatSessionInfo`: stable public session metadata for app integrations

Public error classes:

- `FacadeError`: base exception for public facade integration errors
- `FacadeConfigError`: raised when the selected preset or character is invalid for the text-only facade
- `FacadeProviderError`: raised when provider/model resolution or provider creation fails

### Streaming example

Use this example when you want to see the simplest app-style streaming loop:

```powershell
python examples/app_streaming_text_chat.py --provider openai --model gpt-6-luna
```

It demonstrates this shape:

```python
from framework import FacadeError, create_text_chat_session

try:
    session = create_text_chat_session(provider="openai", model="gpt-6-luna")
    for chunk in session.ask_stream("Hello. Please answer briefly."):
        print(chunk, end="", flush=True)
except FacadeError as e:
    print(f"Framework integration error: {e}")
```

### Reset example

Use this example when your app needs a user-facing "new conversation" or
"clear chat" action:

```powershell
python examples/app_reset_text_chat.py --provider openai --model gpt-6-luna
```

It demonstrates this shape:

```python
from framework import FacadeError, create_text_chat_session

try:
    session = create_text_chat_session(provider="openai", model="gpt-6-luna")
    print(session.ask("Hello. Please answer briefly."))
    session.reset()
    print(session.ask("Start a new short greeting."))
except FacadeError as e:
    print(f"Framework integration error: {e}")
```

`reset()` resets provider-owned conversation state when the underlying provider
supports it. App code should call it through the public `TextChatSession`, not
through internal provider or runtime objects.

### Session info example

Use this example when your app needs to inspect public session metadata and
capability flags:

```powershell
python examples/app_session_info.py --provider openai --model gpt-6-luna
```

### App-facing state/events example

Use this example when your app needs to observe text session events or state
changes:

```powershell
python examples/app_state_events.py --provider openai --model gpt-6-luna
```

### Interrupt example

Use this example when your app needs to request interruption through the public
text session boundary:

```powershell
python examples/app_interrupt_text_chat.py --provider openai --model gpt-6-luna
```

`interrupt()` is a limited public boundary in v4.0.0. It does not guarantee
provider-level hard cancellation, TTS queue cancellation, or realtime voice
barge-in.

### Error handling example

For an app-oriented example of catching public facade errors, run:

```powershell
python examples/app_error_handling.py
```

The default mode is offline-safe. It intentionally demonstrates:

- `FacadeConfigError` for a preset that is not compatible with the text facade
- `FacadeProviderError` for an unsupported direct provider name

You can also use the same example for an optional live turn after setting API keys:

```powershell
python examples/app_error_handling.py --live --provider openai --model gpt-6-luna
```

External apps should normally catch `FacadeError` at the framework boundary, and
may catch `FacadeConfigError` or `FacadeProviderError` when they want more
specific user-facing messages.

## Supported presets

The text facade accepts text-only presets such as:

- `text_chat`
- `bilingual_ja_en`
- other presets where voice input, voice output, VTS, and TTS are disabled

Presets such as `voice_vts` and `text_vts` are rejected by the facade because they require runtime systems outside the text-only public API.

## App integration contract

For a more explicit boundary between external application code and framework internals, see:

- `app_integration_contract.md`

The short version is:

- import from `framework`
- create sessions with `create_text_chat_session()`
- inspect public metadata through `session.info`
- send user text through `ask()` or `ask_stream()`
- reset a text conversation through `reset()`
- request interruption through `interrupt()` when supported
- observe app-facing events through `on_event()` and `on_state_change()`
- catch `FacadeError` at the app boundary
- do not depend on `RuntimeConfig` or internal runtime objects

## Minimal app integration example

Use this example when you want to see how an external application might wrap the framework API:

```powershell
python examples/minimal_app_text_chat.py
```

With provider/model override:

```powershell
python examples/minimal_app_text_chat.py --provider openai --model gpt-6-luna --message "こんにちは。1文で短く返して。"
```

The example shows this shape:

```python
from framework import FacadeError, create_text_chat_session

class MinimalTextChatApp:
    def __init__(self):
        self._session = create_text_chat_session(provider="openai", model="gpt-6-luna")

    @property
    def session_info(self):
        return self._session.info

    def reply(self, user_text: str) -> str:
        return self._session.ask(user_text)
```

This is intentionally different from `examples/public_text_chat.py`, which only demonstrates the smallest direct facade call.

## Import boundary

Importing `framework` should not:

- start the runtime loop
- connect to VTube Studio
- initialize STT/TTS
- create provider clients
- make network calls

Provider clients are created only when `create_text_chat_session()` is called.

## Smoke checks

Offline-safe check:

```powershell
python scripts/smoke_public_facade.py
```

Optional live LLM check using the default chat route:

```powershell
python scripts/smoke_public_facade.py --ask "こんにちは。短く返して"
```

Optional live LLM check using direct provider mode:

```powershell
python scripts/smoke_public_facade.py --provider openai --model gpt-6-luna --ask "こんにちは。短く返して"
```

Minimal direct facade example:

```powershell
python examples/public_text_chat.py
```

Minimal app-style integration example:

```powershell
python examples/minimal_app_text_chat.py
```

Offline error handling example:

```powershell
python examples/app_error_handling.py
```

Provider-selected app-style example:

```powershell
python examples/minimal_app_text_chat.py --provider openai --model gpt-6-luna
```

Session info example:

```powershell
python examples/app_session_info.py --provider openai --model gpt-6-luna
```

App-facing state/events example:

```powershell
python examples/app_state_events.py --provider openai --model gpt-6-luna
```

Interrupt boundary example:

```powershell
python examples/app_interrupt_text_chat.py --provider openai --model gpt-6-luna
```

Voice output app integration example:

```powershell
python examples/app_voice_output_integration.py
```

Voice output real TTS opt-in boundary smoke:

```powershell
python scripts/smoke_voice_output_real_tts_opt_in_boundary.py
```

Voice output real provider execution guard smoke:

```powershell
python scripts/smoke_voice_output_real_provider_execution_guard.py
```

Host app voice output integration handoff smoke:

```powershell
python scripts/smoke_voice_output_host_app_handoff.py
```

See `host_app_voice_output_integration_handoff.md` for the general app-facing voice output handoff policy.


## Future notes

### Voice-friendly output policy

A future version may add a framework-level output policy for TTS-enabled
sessions.

The goal is to make LLM responses easier for speech synthesis to read aloud.

This should be treated as output-quality guidance, not character personality.
It should avoid unnecessary symbols, dense Markdown, tables, and excessive
abbreviations while keeping code, commands, file paths, URLs, environment
variable names, and proper nouns unchanged when necessary.

The policy should be enabled only when audio/TTS output is active.

## Public API inventory

As of v5.0.0 development, the stable public import boundary includes the v4 text APIs plus the provider-neutral voice output boundary:

```python
from framework import (
    FacadeConfigError,
    FacadeError,
    FacadeProviderError,
    TextChatSession,
    TextChatSessionInfo,
    VoiceOutputRequest,
    VoiceOutputResult,
    VoiceOutputSession,
    VoiceOutputSessionInfo,
    create_text_chat_session,
    create_voice_output_session,
)
```

The current app-facing text session supports:

```python
session.ask(text)
session.ask_stream(text)
session.reset()
session.interrupt()
session.on_event(callback)
session.on_state_change(callback)
```

These APIs are intended for external app integration.

The following APIs are planned or being evaluated after the current v4.0.0 text session boundary:

```python
session.close()
```

External apps should not import internal runtime modules such as `core`, provider implementations, STT/TTS clients, VTS clients, plugin manager internals, or runtime loop internals.

For voice output integrations, external apps should not import `tts.voice_engine`, should not own provider voice IDs or API keys, and should not treat local playback as Web evidence. The host app handoff policy is documented in `host_app_voice_output_integration_handoff.md`.

Importing `framework` should remain lightweight and should not load runtime, provider SDK, legacy audio playback, or VTS modules.

## v5.5.0 candidate public real-motion adapter boundary

FW-VTS-0a freezes the existing v5.2.0 root-public motion skeleton before a
future real VTube Studio adapter is implemented.

Host applications use only the Framework root:

```python
from framework import (
    MotionRequest,
    MotionResult,
    create_motion_session,
)

session = create_motion_session(adapter="mock")
result = session.apply_motion(
    MotionRequest.emotion_update("happy")
)
session.close()
```

Current v5.4.0 behavior remains unchanged:

- the mock adapter executes locally;
- real adapter support remains false;
- a closed execution guard returns typed
  `provider_execution_not_allowed`;
- an enabled VTS alias still returns typed `not_implemented`;
- normal import and mock execution do not import pyvts, open WebSockets, read
  token files, or discover private models.

External applications must not import `framework.motion`,
`framework.motion_session`, `live2d`, plugins, internal adapters, or pyvts. They
must not implement a VTS WebSocket client, read token files, or process raw VTS
requests/responses.

The proposed v5.5.0 real adapter remains default-off and unimplemented in
FW-VTS-0a. See `v550_real_motion_adapter_readiness.md`.

## v5.5.0 candidate motion adapter configuration/status

FW-VTS-0b exposes a standalone explicit-only configuration and capability
resolver from the Framework root:

```python
from framework import (
    MotionAdapterExecutionConfig,
    MotionIntent,
    get_motion_adapter_execution_capability,
    resolve_motion_adapter_execution_config,
)

config = resolve_motion_adapter_execution_config(
    adapter="vts",
    real_adapter_enabled=True,
    allow_provider_execution=True,
    endpoint_configured=True,
    runtime_available=True,
    token_available=True,
    model_selected=True,
    configured_intents=(
        MotionIntent.EXPRESSION,
        MotionIntent.EMOTION,
    ),
)

capability = get_motion_adapter_execution_capability(config)
```

The resolver accepts boolean readiness assertions only. Host apps do not pass
endpoint values, tokens, token paths, model paths, hotkey IDs, provider clients,
WebSocket objects, or raw VTS payloads.

A `configured` capability is diagnostic configuration state, not real adapter
availability. `supports_real_adapter` remains false and public
`MotionSession` execution remains `not_implemented` until later composition and
real-transport checkpoints.

## v5.5.0 candidate internal VTube Studio transport boundary

FW-VTS-0c adds provider-specific internal transport symbols under
`framework.vtube_studio_transport`. They are intentionally not exported from
the Framework root.

Host applications and DRC must not import:

```python
from framework.vtube_studio_transport import VTubeStudioTransport
```

They continue to use root-public provider-neutral APIs. MotionSession
composition remains deferred to FW-VTS-0e, so an enabled VTS alias still
returns typed `not_implemented`.

The internal fake executes only deterministic in-memory protocol calls. It does
not connect to VTube Studio, expose hotkey names or IDs in results, or execute
real motion.

## v5.5.0 candidate guarded pyvts transport boundary

FW-VTS-0d adds `framework.vtube_studio_pyvts_transport` as an internal
provider-specific implementation of the frozen FW-VTS-0c transport Protocol.

The following remain internal and are not exported from `framework`:

```python
VTubeStudioPyvtsTransportConfig
VTubeStudioPyvtsClient
VTubeStudioPyvtsClientFactory
VTubeStudioPyvtsModuleImporter
VTubeStudioPyvtsTransport
```

Host applications and DRC must not import these symbols. MotionSession
composition remains deferred to FW-VTS-0e, so the root-public VTS alias still
returns typed `not_implemented`.

The FW-VTS-0d smoke uses only an injected fake pyvts module and fake client.
Actual pyvts import, WebSocket connection, VTube Studio authentication, and real
hotkey execution are not performed.

## v5.5.0 candidate root-public VTS MotionSession composition

FW-VTS-0e keeps the application-facing boundary provider-neutral:

```python
from framework import MotionRequest, create_motion_session
```

The new VTS arguments are keyword-only and default-off. A session enters the
real-capable composition path only when VTS-specific configuration is explicitly
supplied. The earlier call remains a compatibility boundary and still returns
typed `not_implemented`:

```python
create_motion_session(
    adapter="vts",
    real_adapter_enabled=True,
    allow_provider_execution=True,
)
```

An explicitly composed session requires `preflight()` before `apply_motion()`.
Hotkey bindings support only the accepted hotkey-first intents:

```text
expression:<value>
emotion:<value>
gesture:<value>
stop_motion
reset_expression
```

Speaking state, idle motion, and look-at remain unsupported. Endpoint values,
authentication material, hotkey names, provider payloads, and raw exceptions are
never returned through `MotionSessionInfo`, `MotionCapability`, `MotionResult`,
or public events.

The internal composition, bridge, transport, and pyvts configuration types are
not exported from `framework`. Host applications and DRC must not import them.
Actual VTube Studio execution remains NOT_AUTHORIZED in FW-VTS-0e validation.

## v5.5.0 candidate operator acceptance boundary

FW-VTS-0f1 does not add a new root-public runtime API. The operator real-motion
command is a separate CLI and imports only `MotionIntent`, `MotionOutcome`,
`MotionRequest`, and `create_motion_session` from `framework`.

Token bootstrap remains operator-only and is never called by `MotionSession`.
Private token, configuration, and evidence must use absolute paths repository
outside. The operator tools accept pyvts 0.3.3 and loopback only VTube Studio
endpoints.

The source smoke does not perform real provider execution. In FW-VTS-0f1:

```text
real VTS execution: NOT_AUTHORIZED
private token bootstrap: NOT_AUTHORIZED
commit / push: NOT_AUTHORIZED
```

Provider-specific clients, transport/configuration types, private paths, token
material, hotkey names, model identities, and raw payloads remain absent from
the public facade.

<!-- FW-VTS-0f1c-OPTIONAL-STOP-CORRECTIVE -->
## FW-VTS-0f1c optional stop_motion corrective

Baseline:

```text
1f737128554d701150427da4ce1c146759881255
```

Status:

```text
implementation: COMPLETED / AWAITING REVIEW
private token bootstrap: COMPLETED / ACCEPTED / REUSE
real VTS execution: NOT_AUTHORIZED
commit / push: NOT_AUTHORIZED
```

This corrective supersedes the earlier operator-only exact-five requirement.
VTube Studio hotkey acceptance now has four required intents:

```text
expression
emotion
gesture
reset_expression
```

`stop_motion` is optional and may be configured only when the selected adapter
and model have an actually proven stop operation. A four-binding private config
is valid and must report `supports_stop_motion == false`. A five-binding private
config is valid only when its fifth binding is a real stop operation; renaming
`RemoveAllExpressions` or `TriggerAnimation` to `stop_motion` does not prove
stop support.

The operator executes and visually verifies the four required intents. It
executes and verifies `stop_motion` only when the optional binding is present.
Private evidence records:

```text
required_four_intents_verified
stop_motion_supported
stop_motion_verified
optional_stop_motion_contract
```

Accepted bootstrap evidence may remain tied to the accepted bootstrap commit
when that commit is an ancestor of the corrective acceptance commit and
`scripts/operator_v550_vtube_studio_token_bootstrap.py` is unchanged between
the two commits.

The corrective is an exact ten-file surface limited to six documentation files
and four operator/checker scripts. Framework runtime, public API, pyvts
transport, token bootstrap tooling, release files, and DRC are frozen.

<!-- FW-VTS-0f2-REAL-MOTION-ACCEPTANCE-SYNC:BEGIN -->
## FW-VTS-0f2 public real-motion acceptance sync

This block supersedes earlier pre-execution authorization status for the
FW-VTS-0f operator checkpoint. It records only public-safe facts already
accepted by the private evidence validator.

```text
checkpoint: FW-VTS-0f2
status: IMPLEMENTED / AWAITING_REVIEW
accepted framework head: b7b9639dfa1f675ba04a33cd8ce297429f98fd15
accepted bootstrap head: 1f737128554d701150427da4ce1c146759881255
pyvts version: 0.3.3
actual pyvts import: VERIFIED
actual WebSocket connection: VERIFIED
actual VTube Studio authentication: VERIFIED
model loaded: VERIFIED
hotkey inventory loaded: VERIFIED
expression: VERIFIED
emotion: VERIFIED
gesture: VERIFIED
reset_expression: VERIFIED
required four intents: VERIFIED
stop_motion_supported: False
stop_motion_verified: False
optional stop_motion contract: VERIFIED
real hotkey execution: VERIFIED
real motion execution: VERIFIED
operator visual confirmation: COMPLETE
session close: VERIFIED
bridge thread termination: VERIFIED
bootstrap evidence reused: VERIFIED
bootstrap operator unchanged: VERIFIED
private evidence: ACCEPTED_BY_VALIDATOR
DRC repository changed: False
private values recorded in repository: False
real VTS execution repeated by this sync: False
private evidence read by this sync: False
commit / push: NOT_AUTHORIZED
```

No token material, private path, endpoint value, hotkey identity, selector
value, model identity, provider payload, raw exception, evidence document,
or screenshot is part of this public acceptance record.
<!-- FW-VTS-0f2-REAL-MOTION-ACCEPTANCE-SYNC:END -->

<!-- FW-RT6-0b-A-PUBLIC-API-MANIFEST:BEGIN -->
## v6.0.0 development: canonical root-public API manifest

FW-RT6-0b Control A removes the duplicated release-by-release construction of
`framework.__all__`. The ordered root-public compatibility surface is now
defined once in:

```text
framework/public_api.py
```

`framework.__init__` imports the public symbols and assigns:

```python
__all__ = list(PUBLIC_API_NAMES)
```

The manifest preserves the accepted v5.5.0 root-public surface exactly. It does
not remove or rename existing text, voice-input, voice-output, realtime,
interrupt/output-control, or motion symbols.

The OpenAI voice-input compatibility names that were already root-public remain
available through lazy `framework.__getattr__` resolution. They are listed in
`PROVIDER_COMPAT_LAZY_EXPORT_MODULES`; importing `framework` alone does not
import OpenAI, ElevenLabs, VTube Studio, websocket, microphone, playback, or
legacy runtime modules.

Control A does not:

- clean up duplicate `VoiceOutputSession` method definitions;
- change any session-info API or boundary version;
- change capability truthfulness;
- implement unified realtime orchestration;
- execute a provider, network operation, microphone, playback, or VTS action.

```text
checkpoint: FW-RT6-0b Control A
status: IMPLEMENTED / AWAITING_REVIEW
canonical root-public name count: 95
v5.5 root-public compatibility preserved: True
provider compatibility exports lazy: True
next control: FW-RT6-0b Control B
next control authorized: False
```
<!-- FW-RT6-0b-A-PUBLIC-API-MANIFEST:END -->

<!-- FW-RT6-0b-B-VOICE-OUTPUT-SESSION-HYGIENE:BEGIN -->
## v6.0.0 development: VoiceOutputSession lifecycle hygiene

FW-RT6-0b Control B consolidates the accumulated v5.0/v5.1
`VoiceOutputSession` compatibility overrides into one readable implementation.

The public contract remains unchanged:

```text
session.info():
method

session.is_closed:
property

session.close():
idempotent

session.dispose():
close alias

session.create_output():
v5.0-compatible method

session.speak():
v5.1-compatible wrapper
```

A closed session returns a provider-neutral non-playable result from both
`create_output()` and `speak()`:

```text
request_state: failed
public_error_code: session_closed
audio_ready: False
audio_url: None
audio_artifact_ref: None
```

Control B does not change the canonical root-public manifest, provider adapter,
real TTS execution guard, artifact handoff design, version values, or realtime
runtime behavior.

```text
checkpoint: FW-RT6-0b Control B
status: IMPLEMENTED / AWAITING_REVIEW
duplicate VoiceOutputSession methods: False
provider execution: False
network execution: False
audio playback: False
next control: FW-RT6-0b Control C
next control authorized: False
```
<!-- FW-RT6-0b-B-VOICE-OUTPUT-SESSION-HYGIENE:END -->

<!-- FW-RT6-0b-C-VERSION-METADATA:BEGIN -->
## v6.0.0 development: central version and schema metadata

FW-RT6-0b Control C defines source-development and frozen public-contract
versions in one provider-safe module:

```text
framework/version.py
```

The source version identifies the unreleased v6 development line:

```text
framework.__version__: 6.0.0.dev0
latest published release: 5.5.0
```

`framework.__version__` is metadata and is intentionally not added to
`framework.__all__`; the canonical root-public compatibility inventory remains
95 names.

Existing public session and schema values are preserved:

```text
TextChatSessionInfo.api_version: 4.0
VoiceOutputSessionInfo.boundary_version: v5.lazy_provider_adapter
VoiceInputSessionInfo.api_version: 5.2.0
RealtimeSessionInfo.api_version: 5.2.0
MotionSessionInfo.api_version: 5.5.0
FrameworkCapabilities.schema_version: v5.1.capabilities
```

This checkpoint centralizes the literals only. It does not claim that v6.0.0 is
released, correct the known capability-truthfulness gap, compose a real
realtime runtime, import a provider SDK, or execute a network, microphone,
playback, or motion operation.

```text
checkpoint: FW-RT6-0b Control C
status: IMPLEMENTED / AWAITING_REVIEW
public API values changed: False
capability truthfulness changed: False
next control: FW-RT6-0b Control D
next control authorized: False
```
<!-- FW-RT6-0b-C-VERSION-METADATA:END -->

<!-- FW-RT6-0c-B-RESOURCE-RESOLUTION:BEGIN -->
## Installable resource resolution

Public text-chat sessions resolve presets and character data independently of
the process working directory. Existing four text factory parameters remain
positional-compatible; `project_root` is an optional keyword-only compatibility
override for preset and character resources.

Resolution order is explicit `project_root`, then bundled package resources.
Invalid resource names and missing resources return path-safe public errors.
The default public voice-output artifact directory is the system temporary
area under `ai-character-framework/voice_output`, not `./temp/voice_output`.
<!-- FW-RT6-0c-B-RESOURCE-RESOLUTION:END -->

<!-- FW-RT6-1a-A-PUBLIC-IDENTITY:BEGIN -->
## v6 provider-neutral public identity primitives

FW-RT6-1a Control A adds four root-public serialization-friendly identity
types:

```text
SessionId
TurnId
GenerationId
EventSequence
```

The original 95 public names remain in the same order and the new names are
appended, producing 99 canonical root-public names. Framework identities use
kind-specific `fw_*` prefixes and never reuse provider request IDs, paths,
credentials, model IDs, or transport identifiers.

Result correlation fields are policy-locked but not yet wired in this control.
Realtime adoption is Control B, Motion adoption is Control C, and ordered event
sequence/generation fields remain FW-RT6-1c.

```text
checkpoint: FW-RT6-1a Control A
status: IMPLEMENTED / AWAITING_REVIEW
runtime behavior changed: False
provider/network/microphone/playback/VTS execution: False
next control: FW-RT6-1a Control B
next control authorized: False
```
<!-- FW-RT6-1a-A-PUBLIC-IDENTITY:END -->

<!-- FW-RT6-1a-B-REALTIME-IDENTITY-ADOPTION:BEGIN -->
## FW-RT6-1a Control B — realtime identity adoption

Framework-generated realtime sessions and turns now use the root-public
`SessionId` and `TurnId` scalar types. Existing host applications may continue
to pass legacy non-`fw_` string identifiers; those values remain strings. A
valid serialized v6 identity is normalized to its public scalar type, while a
wrong-kind or malformed value in the reserved `fw_` namespace is rejected.

```text
checkpoint: FW-RT6-1a Control B
baseline head: 0b435e407a3fec018dce29b7446082948d1d2307
status: IMPLEMENTED / AWAITING_REVIEW
Framework-generated session identity: SessionId
Framework-generated turn identity: TurnId
legacy host session/turn strings: PRESERVED
valid serialized v6 identities: NORMALIZED
wrong-kind or malformed fw_* identity: REJECTED
root-public names: 99 / UNCHANGED
RealtimeEvent sequence/generation wiring: False
terminal behavior changed: False
provider/network/microphone/playback/VTS execution: False
next control: FW-RT6-1a Control C
next control authorized: False
commit / push: NOT_AUTHORIZED
```

This compatibility path does not promote arbitrary provider request IDs to
Framework-owned identities. Only Framework-generated IDs use the `fw_session_`
and `fw_turn_` formats. Event sequencing, generation correlation, and terminal
model changes remain later controls.
<!-- FW-RT6-1a-B-REALTIME-IDENTITY-ADOPTION:END -->

<!-- FW-RT6-1a-C-MOTION-IDENTITY-ADOPTION:BEGIN -->
## FW-RT6-1a Control C — motion identity adoption

Framework-generated `MotionSession` instances now use the root-public
`SessionId` scalar. `MotionSessionInfo`, `MotionResult`, and callback mappings
preserve one stable session identity across mock, guarded, closed, and composed
VTube Studio paths. Callback mappings serialize the identity as a plain JSON
string.

```text
checkpoint: FW-RT6-1a Control C
baseline head: f740b374a35ed1a448beb6dc17a25427acb547fc
status: IMPLEMENTED / AWAITING_REVIEW
Framework-generated MotionSession identity: SessionId
MotionResult session_id adoption: IMPLEMENTED
legacy host session strings: PRESERVED
valid serialized SessionId: NORMALIZED
wrong-kind or malformed fw_* identity: REJECTED
callback session_id serialization: JSON STRING
MotionRequest request_id changed: False
GenerationId promoted from MotionRequest request_id: False
MotionResult turn_id/generation_id fields added: False
root-public names: 99 / UNCHANGED
VTS composition behavior changed: False
provider/network/microphone/playback/VTS execution: False
next control: FW-RT6-1a Control D
next control authorized: False
commit / push: NOT_AUTHORIZED
```

This control does not invent turn or generation identities for standalone motion
operations. Text, voice-input, and voice-output result correlation remains
deferred, and ordered event sequencing remains FW-RT6-1c.
<!-- FW-RT6-1a-C-MOTION-IDENTITY-ADOPTION:END -->

<!-- FW-RT6-1b-A-LIFECYCLE-MODELS:BEGIN -->
## FW-RT6-1b Control A — public lifecycle primitives

The root-public SDK now defines separate transient phase, terminal turn outcome,
recovery action, and typed transition failure models:

```text
RealtimePhase
TurnOutcome
RecoveryAction
LifecycleTransitionErrorCode
LifecycleTransitionError
```

The original 99 public names remain in the same order and these five names are
appended, producing 104 names. `RealtimeState` and current session/result runtime
behavior remain unchanged in this control. Host applications should treat the
new models as the canonical v6 vocabulary, but must not assume that the current
mock-safe `RealtimeSession` has adopted them until Controls B and C are accepted.

```text
checkpoint: FW-RT6-1b Control A
baseline head: c89ca5f0ae186564a8f7bced2ea7ce1462459172
status: IMPLEMENTED / AWAITING_REVIEW
invalid phase transition: LifecycleTransitionError
first terminal validation: ACCEPTED
terminal registry / duplicate suppression runtime: False
provider/network/microphone/playback/VTS execution: False
next control: FW-RT6-1b Control B
next control authorized: False
commit / push: NOT_AUTHORIZED
```
<!-- FW-RT6-1b-A-LIFECYCLE-MODELS:END -->

<!-- FW-RT6-1b-B-TURN-OUTCOME-ADOPTION:BEGIN -->
## FW-RT6-1b Control B — turn outcome and recovery adoption

`RealtimeTurnResult` now normalizes every terminal result to the root-public
`TurnOutcome` model and exposes one normalized `RecoveryAction`. Existing
terminal `RealtimeState` inputs and value comparisons remain compatible, while
transient states are rejected with `LifecycleTransitionError` code
`phase_outcome_mismatch`.

```text
checkpoint: FW-RT6-1b Control B
baseline head: 6443e524d8bc4e32eb4d7e7ecba75e26244c9f10
status: IMPLEMENTED / AWAITING_REVIEW
RealtimeTurnResult canonical outcome: TurnOutcome
RealtimeTurnResult recovery_action: RecoveryAction
completed default recovery: none
interrupted default recovery: reset_turn
cancelled default recovery: reset_turn
failed default recovery: reset_session
rejected default recovery: reuse_session
closed default recovery: none
cancelled and interrupted: DISTINCT
legacy terminal RealtimeState input/value comparison: PRESERVED
transient RealtimeState as terminal outcome: TYPED REJECTION
RealtimeSession phase adoption: DEFERRED TO CONTROL C
terminal registry: NOT IMPLEMENTED
RealtimeEvent sequence/generation/terminal fields: NOT ADDED
provider/network/microphone/playback/VTS execution: False
next control: FW-RT6-1b Control C
next control authorized: False
commit / push: NOT_AUTHORIZED
```

`rejected` means that active-turn ownership was not acquired. `cancelled` means
an admitted turn ended through an explicit host/session cancellation request.
`interrupted` means an admitted turn ended through barge-in or another
asynchronous interruption. Recovery values describe the next safe action and do
not claim that reset, reconnect, close, or provider hard cancellation already
completed.
<!-- FW-RT6-1b-B-TURN-OUTCOME-ADOPTION:END -->

<!-- FW-RT6-1b-C-REALTIME-PHASE-ADOPTION:BEGIN -->
## Realtime canonical phase guidance

FW-RT6-1b Control C adds `session.phase` as the canonical transient lifecycle
surface. Host applications should inspect `RealtimePhase` for current progress
and `TurnOutcome` for terminal turn meaning.

```python
phase = session.phase
result = session.run_turn(input_text="hello")

assert result.outcome is TurnOutcome.COMPLETED
assert session.phase is RealtimePhase.IDLE
```

The legacy `session.state`, `session.info.state`, and `RealtimeEvent.state`
contracts remain available for v5 compatibility. They are not the canonical v6
terminal model. A closed session has `session.phase is None` and retains
`session.state == RealtimeState.CLOSED`.

This control does not add a canonical phase field to `RealtimeEvent`; ordered v6
event phase, sequence, generation, terminal, and typed payload work remains
FW-RT6-1c.
<!-- FW-RT6-1b-C-REALTIME-PHASE-ADOPTION:END -->

<!-- FW-RT6-1c-A-TYPED-PAYLOADS:BEGIN -->
## Typed realtime event payload foundation

FW-RT6-1c Control A adds eight root-public immutable payload dataclasses and one
public payload-kind discriminator. Host applications may construct, inspect,
and serialize these provider-neutral payloads without importing Framework
internal modules or provider SDKs.

```text
baseline head: 285e546d7065eee24d144a4fc39da82d3097bd1f
root-public prefix preserved: 104 names / SAME ORDER
canonical root-public total: 114
RealtimeEvent payload field adopted: False
RealtimeSession ordered payload emission: False
provider object or raw provider payload exposed: False
```

The payload models distinguish transcript partial/final and response
delta/completed meaning at the data-model level. Control A does not yet attach
them to `RealtimeEvent`; envelope, compatibility adapter, and ordered session
emission work remain Controls B through D.
<!-- FW-RT6-1c-A-TYPED-PAYLOADS:END -->

<!-- FW-RT6-1c-B-REALTIME-EVENT-ENVELOPE:BEGIN -->
## FW-RT6-1c Control B — RealtimeEvent v6 envelope

Status:

```text
IMPLEMENTED / AWAITING_REVIEW
```

Baseline:

```text
a29b90cadcb6b7917499c30cbe753d2c72ea353b
```

`RealtimeEvent` preserves its accepted v5 constructor prefix and legacy
`as_dict()` mapping while appending an optional canonical v6 envelope. The
envelope normalizes Framework-owned sequence and generation identities, the
last observed transient phase, one typed Control A payload, terminal meaning,
and optional public timestamps.

```text
accepted root-public count: 114 / UNCHANGED
legacy RealtimeEvent field prefix: PRESERVED
legacy RealtimeEvent.as_dict keys: PRESERVED
new suffix: sequence / generation_id / phase / payload / terminal / timestamp / monotonic_timestamp
sequence continuity enforcement: False
generation lifecycle ownership: False
automatic clock reads: False
RealtimeSession canonical emission: False
v5 mapping adapter: DEFERRED / CONTROL C
terminal registry / exactly-once suppression: NOT IMPLEMENTED
provider/network/microphone/playback/VTS execution: False
next control: FW-RT6-1c Control C
next control authorized: False
commit / push: NOT_AUTHORIZED
```

`EventSequence` is the authoritative ordering scalar when present. Timestamps
are optional non-negative finite public values and do not establish ordering. A
terminal flag must agree with the event type; this fixes envelope semantics but
does not suppress duplicate terminal events.
<!-- FW-RT6-1c-B-REALTIME-EVENT-ENVELOPE:END -->

<!-- FW-RT6-1c-C-V5-EVENT-ADAPTER:BEGIN -->
## Explicit v5 projection for canonical realtime events

Host applications that still consume the v5 event vocabulary may call
`event.to_v5()` or `event.as_v5_dict()`. Existing v5 events are identity
projections. Canonical v6 events use a fixed immutable mapping, and events with
no honest v5 equivalent return `None`.

```text
checkpoint: FW-RT6-1c Control C
baseline head: 532d7852bfe9370514180800a84bfc0a8e13fa9c
root-public names: 114 / UNCHANGED
legacy callback wiring: UNCHANGED
RealtimeSession ordered v6 emission: DEFERRED TO CONTROL D
partial transcript promoted to completion: False
response delta promoted to completion: False
provider/network/microphone/playback/VTS execution: False
```

The adapter preserves v6 correlation fields on the returned `RealtimeEvent`,
while `as_v5_dict()` intentionally returns only the established ten-key legacy
mapping.
<!-- FW-RT6-1c-C-V5-EVENT-ADAPTER:END -->

<!-- FW-RT6-1c-D-ORDERED-EVENT-ADOPTION:BEGIN -->
## Ordered canonical and legacy realtime callbacks

`RealtimeSession.on_event(callback)` is the canonical v6 callback path. Events
carry session-lifetime `EventSequence`, per-admitted-turn `GenerationId`, typed
payload, terminal state, and automatic public/monotonic timestamps.

`RealtimeSession.on_legacy_event(callback)` is the compatibility path. It emits
only the explicit v5 projections and preserves the correlation and ordering
fields of the canonical source event. `LISTENING_COMPLETED` is intentionally not
projected; `TRANSCRIPT_FINAL` supplies the single legacy voice-input completion.

```text
checkpoint: FW-RT6-1c Control D
baseline head: 007e1577a18c92a1dafdf9ede814b97dc2d0a05c
canonical completed-turn order: 9 events / ADOPTED
legacy completed-turn order: 8 events / ADOPTED
EventSequence starts at 1: True
EventSequence resets between turns: False
GenerationId changes per admitted turn: True
session-only generation: None
rejected-before-admission generation: None
root-public names: 114 / UNCHANGED
terminal registry / exactly-once suppression: DEFERRED
stale-result rejection / overflow queue: DEFERRED
provider/network/microphone/playback/VTS execution: False
commit / push: NOT_AUTHORIZED
```
<!-- FW-RT6-1c-D-ORDERED-EVENT-ADOPTION:END -->

<!-- FW-RT6-1d-A-DETAILED-CAPABILITY-MODELS:BEGIN -->
## Detailed realtime capability model foundation

FW-RT6-1d Control A appends seven immutable root-public models for truthful
capability reporting. `RuntimeCapabilityState` separates configured, runtime
availability, execution guard, fake runtime, real runtime, and a safe
unavailable reason. Stage-specific capability models expose text generation,
voice input, voice output, and motion details without provider objects.

`RealtimeCapabilitySnapshot` supports global and session scope, requires a
positive snapshot generation, and retains the existing v5 realtime summary
booleans as compatibility fields. Session scope requires a public `session_id`.

```text
checkpoint: FW-RT6-1d Control A
baseline head: 4709f0190f3779b83b8cb01a0cd67f6760ff8e35
root-public prefix: 114 names / SAME ORDER
canonical root-public total: 121
new detailed schema: v6.realtime_capabilities
frozen v5.1 capabilities schema changed: False
FrameworkCapabilities builder changed: False
RealtimeSession wiring changed: False
provider/network/microphone/playback/VTS execution: False
```
<!-- FW-RT6-1d-A-DETAILED-CAPABILITY-MODELS:END -->

<!-- FW-RT6-1d-B-GLOBAL-CAPABILITY-AGGREGATION:BEGIN -->
## FW-RT6-1d Control B — truthful global capability aggregation

`get_capabilities()` preserves the v5.1 `FrameworkCapabilities` return type,
keyword-only signature, five summary fields, and `v5.1.capabilities` schema. The
builder no longer reports voice input, realtime, and motion as missing public
boundaries. Their deterministic mock-safe public runtimes are reported as
available fallback capabilities, while real provider or transport success is not
claimed.

The additive `FrameworkCapabilities.realtime_snapshot` field contains one
`v6.realtime_capabilities` global snapshot built from the same authoritative
facts. It separates configured, runtime availability, guard state, fake runtime,
real runtime, and unavailable reason for every stage.

```text
checkpoint: FW-RT6-1d Control B
baseline head: a27b3e17ff7d8158859a5a624e3b03225384bfc8
Control B exact change surface: 10 files
root-public names: 121 / UNCHANGED
v5 compatibility schema: v5.1.capabilities / PRESERVED
detailed schema: v6.realtime_capabilities
voice input summary reason: mock_voice_input_available
realtime summary reason: mock_realtime_available
motion summary reason: mock_motion_available
voice output real runtime default: UNAVAILABLE
provider hard cancel supported: False
TTS pending flush supported: False
RealtimeSession snapshot adoption: False
provider/network/microphone/playback/VTS execution: False
next control: FW-RT6-1d Control C
next control authorized: False
commit / push: NOT_AUTHORIZED
```
<!-- FW-RT6-1d-B-GLOBAL-CAPABILITY-AGGREGATION:END -->

<!-- FW-RT6-1d-C-SESSION-CAPABILITY-ADOPTION:BEGIN -->
## FW-RT6-1d Control C — session-scoped capability adoption

`RealtimeSession.capabilities` now returns one immutable
`RealtimeCapabilitySnapshot` scoped to that Framework-owned session. The
snapshot uses the session's public `SessionId`, starts at generation `1`, and
remains stable for the current session lifetime because Control C adds no
capability refresh or runtime rebinding operation.

The snapshot reports the behavior of the current mock-safe `RealtimeSession`,
not merely the existence of standalone public boundaries:

```text
text generation fake runtime: available
response streaming from RealtimeSession: False
cooperative/provider hard cancel: False / False
voice input fake runtime: available
partial transcript / audio chunk input: False / False
final transcript event: True
voice output fake synthesis stage: available
streaming/cancel/pending flush/audio invalidation: False
motion wired into RealtimeSession: False
real unified runtime available: False
```

Passing `real_runtime_enabled=True` remains a host intent assertion only. The
session records `real_runtime_requested=true` in public-safe metadata but does
not claim that real unified orchestration is available or enabled.

```text
checkpoint: FW-RT6-1d Control C
baseline head: 30166d7e6fdf4291d7ecd475b988bfd1492ae7a3
Control C exact change surface: 6 files
root-public names: 121 / UNCHANGED
create_realtime_session signature changed: False
snapshot scope: session
snapshot generation: 1 / stable
snapshot session_id matches RealtimeSession: True
FrameworkCapabilities global snapshot changed: False
provider/network/microphone/playback/VTS execution: False
terminal registry / stale rejection / queue runtime: DEFERRED
next control: FW-RT6-1d Control D
next control authorized: False
commit / push: NOT_AUTHORIZED
```
<!-- FW-RT6-1d-C-SESSION-CAPABILITY-ADOPTION:END -->

<!-- FW-RT6-2a-A-PUBLIC-SAFETY-PRIMITIVES:BEGIN -->
## FW-RT6-2a Control A — recursive public-safety primitives

The Framework now contains one provider-neutral recursive sanitizer and safe
error-classification foundation in `framework.public_safety`.

Control A changes no existing public session/model consumer. Existing shallow
`_public_mapping` / `_redact_mapping` helpers and the TextChat raw error-event
path remain explicit follow-up work.

```text
baseline head: 463496642f87daac1d280001d0385da1277a9f42
Control A exact change surface: 5 files
root-public names: 121 / UNCHANGED
recursive mapping/list/tuple/dataclass sanitization: IMPLEMENTED
secret-like key policy centralized: IMPLEMENTED
private path redaction primitive: IMPLEMENTED
raw exception serialization by utility: False
safe error classification primitive: IMPLEMENTED
existing consumer migration: DEFERRED / Control B
TextChat raw error event correction: DEFERRED / Control C
provider/network/microphone/playback/VTS execution: False
next control: FW-RT6-2a Control B
next control authorized: False
commit / push: NOT_AUTHORIZED
```
<!-- FW-RT6-2a-A-PUBLIC-SAFETY-PRIMITIVES:END -->

<!-- FW-RT6-2a-B-CORE-CONSUMER-MIGRATION:BEGIN -->
## FW-RT6-2a Control B — core public metadata consumer migration

Five established private `_public_mapping` helpers now delegate to
`framework.public_safety.public_mapping()`:

```text
framework/realtime.py
framework/voice_input.py
framework/motion.py
framework/output_control.py
framework/realtime_capabilities.py
```

The private helper names remain as compatibility wrappers. Their behavior is
upgraded from shallow redaction/copying to recursive immutable sanitization.

```text
baseline head: b351cf74a5b20e55a4aede8746841c05a58bfbb9
Control B exact change surface: 9 files
root-public names: 121 / UNCHANGED
core compatibility helpers delegated: 5
nested credential redaction: PASS
nested private path redaction: PASS
raw exception retained: False
TextChat raw error event correction: DEFERRED / Control C
all repository metadata paths claimed migrated: False
provider/network/microphone/playback/VTS execution: False
next control: FW-RT6-2a Control C
next control authorized: False
commit / push: NOT_AUTHORIZED
```
<!-- FW-RT6-2a-B-CORE-CONSUMER-MIGRATION:END -->

<!-- FW-RT6-2a-C-TEXT-CHAT-ERROR-SAFETY:BEGIN -->
## FW-RT6-2a Control C — TextChat public error safety

`TextChatSession.ask_stream()` preserves its existing exception re-raise behavior,
but its public `error` event no longer contains a raw exception string or
exception class name.

The event now exposes only:

```text
public_error_code
safe_message
retryable
public_metadata
```

`TextChatSession.ask_result()` and the streaming error event use the same
provider-neutral classification helper. Classification is based on known
exception types and the text-chat operation context; it does not inspect
`str(error)`, `repr(error)`, provider payloads, or exception class names.

```text
baseline head: 4e1cf483f9e6568033e2b9b00e6bb7d3b0d404f9
Control C exact change surface: 5 files
root-public names: 121 / UNCHANGED
TextChatSessionEvent public type: UNCHANGED
ask_stream exception re-raise: PRESERVED
raw exception string in error event: False
exception class name in error event: False
ask_result safe classifier adoption: True
streaming event safe classifier adoption: True
provider/network/microphone/playback/VTS execution: False
next control: FW-RT6-2a Control D
next control authorized: False
commit / push: NOT_AUTHORIZED
```
<!-- FW-RT6-2a-C-TEXT-CHAT-ERROR-SAFETY:END -->

<!-- FW-RT6-2b-A-EVENT-HUB-PRIMITIVES:BEGIN -->
## FW-RT6-2b Control A — realtime event-hub primitives

Control A adds an internal provider-neutral event hub foundation. It does not
change `RealtimeSession`, root-public names, current callback signatures, or
runtime stage behavior.

The primitive provides:

```text
session-local EventSequence allocation
opaque callback registration token
canonical / legacy callback channels
callback exception isolation
synchronous serialized delivery
bounded event history
slow subscriber accounting
non-silent overflow factory and counters
concurrent / reentrant emission serialization
idempotent close and post-close rejection
```

The initial slow-subscriber policy is deterministic:

```text
delivery:
synchronous and serialized

automatic timeout:
False

automatic eviction:
False

exception escapes emitter:
False

slow callback:
retained and counted
```

```text
baseline head: 89c0ba7ccf150658c5bace612e68bce876db4223
Control A exact change surface: 5 files
root-public names: 121 / UNCHANGED
RealtimeSession adoption: DEFERRED / Control B
typed RealtimeEvent overflow adoption: DEFERRED / Control B
close-path integration hardening: DEFERRED / Control C
provider/network/microphone/playback/VTS execution: False
next control: FW-RT6-2b Control B
next control authorized: False
commit / push: NOT_AUTHORIZED
```
<!-- FW-RT6-2b-A-EVENT-HUB-PRIMITIVES:END -->

<!-- FW-RT6-2b-B-REALTIME-SESSION-HUB-ADOPTION:BEGIN -->
## FW-RT6-2b Control B — RealtimeSession event-hub adoption

`RealtimeSession` now delegates canonical and legacy callback registration,
session-lifetime sequence allocation, callback delivery, bounded history, and
overflow accounting to the accepted Control A event hub.

The existing callback methods remain source-compatible when their return values
are ignored. They now return opaque string tokens:

```text
on_event(callback) -> str
on_legacy_event(callback) -> str
off_event(token) -> bool
```

`off_event()` removes either callback channel by token and is idempotent.

The session exposes immutable snapshots:

```text
event_history:
tuple[RealtimeEvent, ...]

event_diagnostics:
Mapping[str, int]
```

The fixed initial runtime policy is:

```text
history limit:
64 events

delivery:
synchronous / serialized

callback exception breaks turn:
False

slow callback:
retained and counted

overflow:
typed RealtimeEventType.EVENT_OVERFLOW

overflow payload:
DiagnosticEventPayload

overflow v5 projection:
None
```

The event that fills an already-full history is accepted first. Its typed
overflow diagnostic is then accepted with the next `EventSequence`. Both are
included in canonical delivery and bounded history. The overflow event does not
enter the legacy callback channel.

```text
baseline head: cee3f68ec3254a8d99a7f4c0e1f911deb1f3496f
Control B exact change surface: 5 files
root-public names: 121 / UNCHANGED
RealtimeEvent public model changed: False
RealtimeSession factory signature changed: False
canonical completed-turn order changed: False
legacy completed-turn order changed: False
callback exception breaks turn: False
bounded event history adopted: True
typed EVENT_OVERFLOW adopted: True
post-close active-event rejection: DEFERRED / Control C
session lifecycle state lock hardening: DEFERRED / Control C
terminal registry: DEFERRED / FW-RT6-2c
provider/network/microphone/playback/VTS execution: False
next control: FW-RT6-2b Control C
next control authorized: False
commit / push: NOT_AUTHORIZED
```
<!-- FW-RT6-2b-B-REALTIME-SESSION-HUB-ADOPTION:END -->

<!-- FW-RT6-2b-C-CLOSE-CONCURRENCY-HARDENING:BEGIN -->
## FW-RT6-2b Control C — close and operation-order hardening

`RealtimeSession` now owns an operation-level reentrant lock around event-producing
public operations. A concurrent operation waits for the current operation to
finish, so its lifecycle-state writes and event groups do not interleave.

A same-thread `close()` request raised from an event callback is deferred until
the outer operation finishes. The admitted operation therefore completes its
already-started event sequence before one `SESSION_CLOSED` event is emitted.

```text
serialized operations:
emit_created
run_turn
interrupt
flush_output
decide_barge_in
set_barge_in_policy
close

reentrant close during operation:
deferred

concurrent close during operation:
waits for operation boundary

SESSION_CLOSED event:
emitted once

hub seal:
immediately after SESSION_CLOSED delivery

callbacks retained after close:
False
```

After close, public methods preserve typed result behavior without emitting any
new active event:

```text
run_turn:
RealtimeTurnResult.closed / no event

interrupt:
InterruptResult.already_closed / no event

flush_output:
OutputFlushResult.closed / no event

decide_barge_in:
rejected decision / no event

emit_created:
LifecycleTransitionError(SESSION_CLOSED) / no event

set_barge_in_policy:
LifecycleTransitionError(SESSION_CLOSED) / no event

on_event / on_legacy_event:
LifecycleTransitionError(SESSION_CLOSED)
```

The bounded history and typed overflow policy from Control B are unchanged.
An overflow diagnostic accepted during the close operation is part of that
operation; after `close()` returns, no event can be accepted.

```text
baseline head: ee896aad3c9f6d38521c3da08505e77f0c60c1c0
Control C exact change surface: 7 files
root-public names: 121 / UNCHANGED
RealtimeEvent public model changed: False
RealtimeSession factory signature changed: False
operation-level lock: RLock
reentrant close deferred: True
concurrent operation groups interleave: False
SESSION_CLOSED emitted once: True
event hub closed after close: True
close後active event: False
terminal registry: DEFERRED / FW-RT6-2c
provider/network/microphone/playback/VTS execution: False
next control: FW-RT6-2b Control D
next control authorized: False
commit / push: NOT_AUTHORIZED
```
<!-- FW-RT6-2b-C-CLOSE-CONCURRENCY-HARDENING:END -->

<!-- FW-RT6-2c-A-TERMINAL-REGISTRY-PRIMITIVES:BEGIN -->
## FW-RT6-2c Control A — terminal registry primitive foundation

Control A adds an internal provider-neutral terminal registry primitive. It is
not exported from the Framework root and is not yet adopted by
`RealtimeSession`.

```text
registry scope:
one future RealtimeSession

registry key:
TurnId or compatible legacy turn string

first terminal commit:
accepted atomically

same-outcome retry:
duplicate_terminal / suppressed

different-outcome retry:
terminal_regression / suppressed

late non-terminal admission:
rejected after terminal commit

terminal record:
immutable

terminal reason/result retention:
internal record

diagnostics:
counts only

duplicate/regression exception escapes caller:
False

multi-thread first-terminal winner:
exactly one

root-public names:
121 / unchanged
```

The first accepted record retains normalized `TurnOutcome`,
`RecoveryAction`, a reason string, and an optional typed result object. Later
attempts never replace that record.

The primitive uses the accepted `validate_terminal_transition(...)` semantics
but converts duplicate/regressive attempts into immutable suppression decisions
instead of raising through the runtime path.

```text
RealtimeSession adoption:
DEFERRED / FW-RT6-2c Control B

terminal event/result integration:
DEFERRED / FW-RT6-2c Control B

integration race and late-event hardening:
DEFERRED / FW-RT6-2c Control C

generation stale-result rejection:
DEFERRED / FW-RT6-2d

provider/network/microphone/playback/VTS execution:
False

commit / push:
NOT_AUTHORIZED
```
<!-- FW-RT6-2c-A-TERMINAL-REGISTRY-PRIMITIVES:END -->

<!-- FW-RT6-2c-B-REALTIME-SESSION-TERMINAL-ADOPTION:BEGIN -->
## FW-RT6-2c Control B — RealtimeSession terminal-registry adoption

`RealtimeSession` now owns one internal `RealtimeTerminalRegistry` and routes its
current mock `TURN_COMPLETED` event/result path through one first-terminal
commit boundary.

```text
registry scope:
one RealtimeSession

current session-owned terminal path:
TURN_COMPLETED

terminal ownership commit:
before terminal event delivery

terminal callback observes committed result:
True

same turn_id run_turn retry:
returns first committed result

same turn_id retry emits lifecycle events:
False

same turn_id retry terminal event:
False

first terminal event count per turn:
1

first terminal result replaced:
False
```

The accepted result is stored before the terminal event is delivered. Because
callback delivery is synchronous, a `TURN_COMPLETED` callback can read
`terminal_results` and `terminal_diagnostics` and observe the committed record.

New public `RealtimeSession` read-only surfaces:

```text
terminal_results:
tuple[RealtimeTurnResult, ...]

terminal_diagnostics:
Mapping[str, int]
```

`terminal_results` contains the stored first-terminal results in commit order.
`terminal_diagnostics` contains count-only registry diagnostics:

```text
terminal_commit_count
duplicate_terminal_count
terminal_regression_count
late_non_terminal_count
registry_size
```

No internal registry class or record class is exported from the Framework root.
`RealtimeEvent`, `RealtimeTurnResult`, and the session factory signature remain
unchanged.

```text
root-public names:
121 / unchanged

RealtimeEvent public model changed:
False

RealtimeTurnResult public model changed:
False

create_realtime_session signature changed:
False

event_diagnostics keys changed:
False

terminal reason/result retained:
True

duplicate terminal event suppression:
ADOPTED FOR CURRENT SESSION TERMINAL PATH

reentrant late non-terminal rejection:
DEFERRED / FW-RT6-2c Control C

multi-thread session integration race:
DEFERRED / FW-RT6-2c Control C

generation stale-result rejection:
DEFERRED / FW-RT6-2d

provider/network/microphone/playback/VTS execution:
False

commit / push:
NOT_AUTHORIZED
```
<!-- FW-RT6-2c-B-REALTIME-SESSION-TERMINAL-ADOPTION:END -->

<!-- FW-RT6-2c-C-REENTRANT-LATE-NON-TERMINAL:BEGIN -->
## FW-RT6-2c Control C — reentrant late non-terminal rejection

Control C applies the session terminal registry to every turn-scoped
non-terminal transition before phase, state, sequence, history, or callback
mutation.

```text
turn_id is None:
not a turn-registry admission

TURN_COMPLETED / TURN_INTERRUPTED / TURN_CANCELLED / TURN_FAILED / TURN_REJECTED:
terminal path / not a non-terminal admission

SESSION_CLOSED:
session terminal / not classified as a turn terminal

all other events with a turn_id:
RealtimeTerminalRegistry.admit_non_terminal(turn_id) required
```

A rejected late transition stops the current public operation immediately. It
emits no diagnostic event, allocates no sequence, adds no history entry, invokes
no callback, and does not change session phase, state, active generation, or the
first terminal record.

```text
late rejection diagnostics:
terminal_diagnostics["late_non_terminal_count"] only

STALE_RESULT_DROPPED:
not used / deferred to FW-RT6-2d

event_diagnostics keys:
unchanged
```

Existing typed results are reused without adding a root-public type:

```text
late interrupt / cancel_current_turn:
InterruptResult.no_active_turn

late output flush:
OutputFlushResult.nothing_to_flush

late barge-in decision:
BargeInDecision.rejected

same terminal turn run_turn retry:
first committed RealtimeTurnResult object
```

`cancel_current_turn()` now resolves the active turn while holding the accepted
session operation lock. Concurrent same-session operations remain serialized.
For concurrent `run_turn(...)` calls with one shared turn ID, exactly one full
lifecycle group executes; all other callers return the first committed result
without emitting a duplicate lifecycle group.

```text
root-public names:
121 / unchanged

RealtimeEvent public model changed:
False

RealtimeTurnResult public model changed:
False

create_realtime_session signature changed:
False

provider/network/microphone/playback/VTS execution:
False

generation stale-result rejection:
DEFERRED / FW-RT6-2d

aggregate tasklist/gap sync:
DEFERRED / FW-RT6-2c Control D

commit / push:
NOT_AUTHORIZED
```
<!-- FW-RT6-2c-C-REENTRANT-LATE-NON-TERMINAL:END -->

<!-- FW-RT6-2d-A-GENERATION-GATE-PRIMITIVES:BEGIN -->
## FW-RT6-2d Control A — provider-neutral generation gate primitives

Control A adds an internal session-agnostic freshness primitive for future
realtime stage completions. It does not wire `RealtimeSession`, emit
`STALE_RESULT_DROPPED`, change the public event envelope, or execute a provider.

`RealtimeGenerationGate.start_generation(turn_id)` creates a fresh opaque
GenerationId for one admitted turn. Starting another generation first retires
the active generation with `GenerationAdvanceReason.NEW_TURN`.

```text
GenerationAdvanceReason:
new_turn
interrupt
cancel
reset
session_closed
turn_terminal
```

`RealtimeStageCompletionEnvelope` carries one internal stage completion:

```text
turn_id
generation_id
stage
value (internal / repr=False)
```

`RealtimeGenerationGate.admit_completion(envelope)` performs one atomic
freshness decision:

```text
current generation + matching turn:
ACCEPTED

retired generation:
STALE / retired_generation / retirement reason retained

unknown generation:
STALE / unknown_generation

current generation + different turn:
STALE / turn_mismatch
```

The generation gate does not impose single-consumer semantics. Multiple
completions from one current generation may be accepted. Terminal exactly-once
ownership remains the responsibility of the accepted terminal registry.

Read-only primitive diagnostics are immutable and count-only:

```text
generation_start_count
generation_advance_count
accepted_completion_count
stale_completion_count
active_generation_count
registry_size
```

No-active `advance(...)` is an idempotent no-op and does not change diagnostics.
The internal module is not imported or exported by `framework` root.

```text
checkpoint:
FW-RT6-2d Control A

status:
IMPLEMENTED / AWAITING_REVIEW

exact change surface:
5 files

root-public names:
121 / unchanged

RealtimeSession adoption:
DEFERRED / Control B

STALE_RESULT_DROPPED runtime emission:
DEFERRED / Control B

VTS semantic alignment:
DEFERRED / Control C

provider/network/microphone/playback/VTS execution:
False

Control B:
NOT_AUTHORIZED

commit / push:
NOT_AUTHORIZED
```
<!-- FW-RT6-2d-A-GENERATION-GATE-PRIMITIVES:END -->

<!-- FW-RT6-2d-B-REALTIME-SESSION-GENERATION-ADOPTION:BEGIN -->
## FW-RT6-2d Control B — RealtimeSession generation-gate adoption

Control B adopts the accepted Control A generation gate inside
`RealtimeSession`. The gate remains internal and is imported lazily when a
session instance is created, so `import framework` preserves provider/runtime
import safety and does not eagerly load the internal gate module.

```text
exact change surface:
6 files

root-public names:
121 / unchanged

RealtimeEvent public model changed:
False

RealtimeTurnResult public model changed:
False

create_realtime_session signature changed:
False
```

The sixth file is the accepted Control A primitive smoke. Its historical
candidate-surface assertion is advanced to the Control B candidate so the
primitive regression remains executable after session adoption.

### Session ownership and correlation

Each session owns one `RealtimeGenerationGate`. A new admitted turn starts a
fresh generation through the gate. `_active_generation_id` remains the
correlation identity for the currently executing event group, while the gate is
the freshness source of truth.

```text
new turn:
fresh generation / prior active generation retired by new_turn

terminal event:
retains the turn generation

first terminal commit:
generation retired by turn_terminal before terminal callback delivery
```

### Central completion ingress

All future stage completions must pass through one internal session ingress:

```text
_apply_stage_completion(envelope, deliver=...)
```

Freshness admission and `deliver(value)` execute under the same reentrant
session operation lock.

```text
current generation + matching turn:
accepted / delivered once

retired generation:
rejected / not delivered

unknown generation:
rejected / not delivered

current generation + different turn:
rejected / not delivered
```

A stale completion never mutates session state, phase, terminal registry, or the
original stage result surface.

### Typed stale diagnostic

When the session is open, one rejected completion emits one canonical v6-only
diagnostic:

```text
type:
STALE_RESULT_DROPPED

payload:
DiagnosticEventPayload

code:
stale_stage_completion

drop_reason:
retired_generation | unknown_generation | turn_mismatch

safe_message:
Stale realtime stage completion was dropped.

legacy projection:
None
```

The event retains the rejected envelope's turn and generation IDs. For a
retired generation, `public_metadata.retired_by` contains only the stable
retirement reason. Completion values, provider objects, raw payloads, raw
exceptions, private paths, endpoints, and credentials are not copied.

After `close()` is requested, stale completion delivery remains rejected but no
new stale diagnostic event is emitted. Count-only observability remains
available through `generation_diagnostics`.

### Advance ordering

```text
normal first terminal:
turn_terminal before terminal event callbacks

interrupt of current generation:
interrupt before INTERRUPT_REQUESTED

cancel_current_turn:
cancel before INTERRUPT_REQUESTED

first close request:
session_closed before deferred-close decision

no-active interrupt:
no advance

unrelated explicit-turn interrupt:
current generation preserved

duplicate close:
no advance
```

No public reset method is added. `reset` remains a defined internal retirement
reason for a later reset boundary.

### Additive diagnostics

`RealtimeSession.generation_diagnostics` is an immutable read-only mapping with
exact keys:

```text
generation_start_count
generation_advance_count
accepted_completion_count
stale_completion_count
active_generation_count
registry_size
```

Existing `event_diagnostics` and `terminal_diagnostics` keys remain unchanged.

```text
checkpoint:
FW-RT6-2d Control B

status:
IMPLEMENTED / AWAITING_REVIEW

Control A:
ACCEPTED / REGRESSION VERIFIED

Control C race and VTS alignment:
NOT_AUTHORIZED

provider/network/microphone/playback/VTS execution:
False

commit / push:
NOT_AUTHORIZED
```
<!-- FW-RT6-2d-B-REALTIME-SESSION-GENERATION-ADOPTION:END -->

<!-- FW-RT6-2d-C-RACE-VTS-ALIGNMENT:BEGIN -->
## FW-RT6-2d Control C — generation race and VTS alignment

Control C is docs/test-only. The accepted Control B runtime source is unchanged.
It verifies that stage-completion application and every generation-invalidating
operation are linearized by the same reentrant session operation lock.

```text
exact change surface:
6 files / docs-test-only

runtime source changed:
False

root-public names:
121 / unchanged
```

### Session race rule

The operation that first owns the session operation lock wins.

```text
completion application wins:
freshness accepted / deliver(value) completes before invalidation

generation advance wins:
completion stale / deliver(value) is never called
```

The rule is verified for interrupt, cancel, close, and new-turn replacement.
First terminal commit retires the generation by `turn_terminal` before terminal
callback delivery. A same-generation completion re-entered from the terminal
callback is stale and cannot change the retained terminal result.

Stale text-generation deltas, voice-output artifacts, and motion completions are
not copied into their original delivery surfaces. Open-session drops emit one
canonical v6-only `STALE_RESULT_DROPPED`; close-requested and post-close drops
remain count-observable without post-close event emission.

### VTube Studio alignment

The existing VTube Studio transport source is not changed. Its operation-local
`_lifecycle_generation` capture, post-await generation checks, and close-time
generation increment implement the same semantic rule:

```text
operation completion before close generation advance:
completion may be applied

close generation advance before operation completion:
late completion suppressed
```

Control C verifies source ordering and executes an injected in-memory async
client. It does not import real `pyvts`, open a network connection, read private
configuration, trigger a real hotkey, or execute real motion.

```text
checkpoint:
FW-RT6-2d Control C

status:
IMPLEMENTED / AWAITING_REVIEW

Control A:
ACCEPTED / REGRESSION VERIFIED

Control B:
ACCEPTED / REGRESSION VERIFIED

race linearization:
VERIFIED

VTS lifecycle-generation alignment:
VERIFIED / SOURCE UNCHANGED

Control D:
NOT_AUTHORIZED

provider/network/microphone/playback/VTS execution:
False

commit / push:
NOT_AUTHORIZED
```
<!-- FW-RT6-2d-C-RACE-VTS-ALIGNMENT:END -->


<!-- FW-RT6-3a-A-STAGE-PROTOCOL-FOUNDATION:BEGIN -->
## v6.0.0 provider-neutral realtime stage protocol foundation

FW-RT6-3a Control A introduces `framework.realtime_stage` as an explicitly
stable public package. It defines `RealtimeStageContext`,
`RealtimeStageResultEnvelope`, the four provider-neutral stage kinds, and the
`VoiceInputStage`, `TextGenerationStage`, `VoiceOutputStage`, and `MotionStage`
protocols.

Every stage exposes `preflight`, `capability`, `start`, `cancel`, and `close`
without provider clients, raw provider payloads, provider cancel handles, private
paths, or credentials in the public signatures. Stage results retain
session/turn/generation correlation, and result values are omitted from envelope
`repr`.

Control A preserves the canonical 121-name root surface. The stage package is
available through explicit stable public package import; `framework` root does
not import it yet. RealtimeSession injection and factory changes are deferred to
Control B and are not authorized by this checkpoint.

```text
checkpoint: FW-RT6-3a Control A
baseline head: 6fe95075e1c9ae9e62150eb9844edfe9f004a8e2
status: IMPLEMENTED / AWAITING_REVIEW
exact change surface: 5 files
stable public package: framework.realtime_stage
root-public names: 121 / UNCHANGED
RealtimeSession injection: DEFERRED / Control B
provider / network / microphone / playback / real VTS execution: False
DRC repository accessed or changed: False
root-draft stash accessed or changed: False
Control B: NOT_AUTHORIZED
commit / push: NOT_AUTHORIZED
```
<!-- FW-RT6-3a-A-STAGE-PROTOCOL-FOUNDATION:END -->


<!-- FW-RT6-3a-B-STAGE-INJECTION:BEGIN -->
## v6.0.0 provider-neutral RealtimeSession stage injection

FW-RT6-3a Control B extends `create_realtime_session(...)` with optional,
keyword-only `voice_input_stage`, `text_generation_stage`,
`voice_output_stage`, and `motion_stage` bindings. Supplied objects are checked
against the stable `framework.realtime_stage` protocols and matching stage kind
without calling provider or stage lifecycle methods during construction.

The canonical 121-name root-public surface is unchanged. Ordinary root import
and no-stage session creation still do not load `framework.realtime_stage` or a
provider SDK. A session reports only canonical injected stage kinds and
count-only stage close diagnostics; it does not expose raw implementation
objects or close exceptions.

Injected stages are not yet executed by `run_turn()`. Control B establishes the
provider-neutral composition boundary and once-only close ownership while
preserving the accepted mock turn path. Stage orchestration and capability
composition remain deferred.

```text
checkpoint: FW-RT6-3a Control B
baseline head: af474e2ceec9988bec1b7e7fadfe2d4037774597
status: IMPLEMENTED / AWAITING_REVIEW
exact change surface: 5 files
factory stage slots: 4 / KEYWORD-ONLY
fake stage injection: PASS
constructor stage execution: False
run_turn injected stage execution: False
session close owns stage close: True / ONCE
root-public names: 121 / UNCHANGED
provider SDK root import: False
real orchestration: False
provider / network / microphone / playback / real VTS execution: False
Control C: NOT_AUTHORIZED
commit / push: NOT_AUTHORIZED
```
<!-- FW-RT6-3a-B-STAGE-INJECTION:END -->

<!-- FW-RT6-3b-A-DETERMINISTIC-FAKE-RUNTIME:BEGIN -->
## Deterministic fake runtime test-support package

`framework.realtime_fake_runtime` is an explicit provider-neutral test-support
package. It is not re-exported from `framework` root. Its deterministic
controller uses integer ticks and insertion-order scheduling so the same fake
race produces the same callback order and metadata-free trace signature on
every run.

The package supports stage pause/resume, artificial delay, late completion,
duplicate terminal, cancellation timeout, and queue overflow injection. Public
action and trace metadata pass through the Framework public-safety sanitizer;
callbacks and raw exception values are never placed in trace records.

Control A is standalone infrastructure. It does not invoke injected
`RealtimeSession` stages, replace the current mock `run_turn()` path, or claim
generation-gate/terminal-registry adoption. Control B remains separately
authorized.

```text
checkpoint: FW-RT6-3b Control A
explicit import: framework.realtime_fake_runtime
root import loads fake runtime: False
root-public names: 121 / UNCHANGED
wall-clock sleep: False
background scheduler thread: False
provider SDK root import: False
network / microphone / playback / real VTS execution: False
race reproducible: True
RealtimeSession orchestration changed: False
Control B: NOT_AUTHORIZED
commit / push: NOT_AUTHORIZED
```
<!-- FW-RT6-3b-A-DETERMINISTIC-FAKE-RUNTIME:END -->

<!-- FW-RT6-3b-B-GATE-TERMINAL-ADOPTION:BEGIN -->
## Deterministic fake-runtime adoption harness

`DeterministicRealtimeRaceHarness` is an explicit test-support object in
`framework.realtime_fake_runtime`. It composes the deterministic scheduler with
the accepted internal `RealtimeGenerationGate` and
`RealtimeTerminalRegistry`, allowing tests to observe real stale-completion and
duplicate-terminal decisions without provider execution.

The harness and its decision records are not re-exported from `framework` root.
They do not alter the 121-name root surface or the public
`RealtimeSession` constructor. They do not provide a real provider adapter,
background scheduler, event-hub trace stream, or unified production turn
orchestrator.

```text
checkpoint: FW-RT6-3b Control B
explicit import: framework.realtime_fake_runtime
generation gate adoption: True
terminal registry adoption: True
late completion actual stale decision: True
duplicate terminal actual first/duplicate decision: True
root-public names: 121 / UNCHANGED
RealtimeSession orchestration changed: False
event-hub trace projection: DEFERRED
provider SDK / network / microphone / playback / real VTS execution: False
Control C: NOT_AUTHORIZED
commit / push: NOT_AUTHORIZED
```
<!-- FW-RT6-3b-B-GATE-TERMINAL-ADOPTION:END -->

<!-- FW-RT6-6a-A-VOICE-SYNTHESIS-PROTOCOL:BEGIN -->
## v6.0.0 stable voice-synthesis generation protocol package

Advanced Framework composition and typing code may explicitly import
`framework.realtime_voice_output`. Control A adds provider-neutral synthesis
work identity, result/active/cancel models, a provider-adapter protocol, and a
synthesis-stage protocol without expanding the 127-name `framework` root API.

```text
SynthesisWorkId:
fw_synthesis_<32 lowercase hex>

correlation:
session / turn / generation / work

active generation public snapshot:
context + work_id only

provider details public:
False
```

Existing root-facing `VoiceOutputSession`, `VoiceOutputRequest`,
`VoiceOutputResult`, and the existing `framework.realtime_stage.VoiceOutputStage`
remain unchanged. Provider adapter adoption and concrete active-generation state
are deferred to FW-RT6-6a Control B.

```text
checkpoint: FW-RT6-6a Control A
status: IMPLEMENTED / AWAITING_REVIEW
root-public names: 127 / UNCHANGED
provider/network/microphone/playback/real VTS execution: False
Control B: NOT_AUTHORIZED
commit / push: NOT_AUTHORIZED
```
<!-- FW-RT6-6a-A-VOICE-SYNTHESIS-PROTOCOL:END -->

<!-- FW-RT6-6a-B-PROVIDER-ACTIVE-ADOPTION:BEGIN -->
## Voice-synthesis active-generation reference adoption

FW-RT6-6a Control B adopts the stable `VoiceSynthesisProviderAdapter`
capability shape in the existing private voice-output adapter layer. Capability
inspection stays provider-neutral and does not execute or eagerly import the
configured provider SDK.

`ProviderNeutralVoiceSynthesisStage` is the internal/reference implementation
used to prove thread-safe `active_generation` observability. It remains outside
`framework.realtime_voice_output.__all__`, so the accepted seven-name stable
package surface and the 127-name `framework` root API do not change.

```text
active_generation public fields: context / work_id
generation_cancel_supported = False
provider_hard_cancel_supported = False
matching active cancel result: UNSUPPORTED
future cancellation/invalidation executor: FW-RT6-6d
provider/network/microphone/playback/real VTS execution: False
root-public names: 127 / UNCHANGED
```

```text
checkpoint: FW-RT6-6a Control B
baseline head: 5a509c9ddc18cd55dc84b264193bab973c176ee6
status: IMPLEMENTED / AWAITING_REVIEW
Control C: NOT_AUTHORIZED
commit / push: NOT_AUTHORIZED
```
<!-- FW-RT6-6a-B-PROVIDER-ACTIVE-ADOPTION:END -->

<!-- FW-RT6-6b-A-OPAQUE-ARTIFACT-STORE:BEGIN -->
## v6 opaque voice artifact store foundation

FW-RT6-6b Control A adds the explicitly stable package
`framework.voice_artifacts` without changing the root-public facade.

```text
root-public names: 127 / UNCHANGED
stable package: framework.voice_artifacts
opaque artifact ID: fw_voice_artifact_<32 lowercase hex>
```

The package defines the Framework-owned `VoiceArtifactStore` contract and
public-safe artifact lifecycle records. Local storage paths stay private to the
store implementation. `VoiceArtifactRef` remains the app-facing handoff type;
callers must not interpret its artifact ID as a path or provider value.

Store lifecycle operations are provider-neutral:

```text
store
resolve
open
delete
expire
bind_generation
```

Only valid artifacts may be opened. Expired or deleted artifacts are not
playable through the Framework store boundary. Generation binding is performed
by Framework orchestration after provider synthesis and does not add
`GenerationId` to the provider-adapter request contract.

Control A is foundation-only. Real provider adoption and removal of the legacy
`str(artifact_path)` result remain Control B; URL/artifact-result enforcement is
completed there. Pending synthesis work, active cancellation/invalidation, and
host playback are separate later controls.
<!-- FW-RT6-6b-A-OPAQUE-ARTIFACT-STORE:END -->

<!-- FW-RT6-6c-A-BOUNDED-PENDING-QUEUE:BEGIN -->
## v6 bounded pending voice-output queue foundation

FW-RT6-6c Control A adds the explicitly stable package
`framework.realtime_voice_output_queue` without changing the 127-name root
facade.

The stable surface represents only pending synthesis work. Public pending items
contain `RealtimeStageContext` plus `SynthesisWorkId`; request text and provider
objects are not part of the public pending snapshot.

```text
bounded pending depth: configurable / >= 1
enqueue: typed ACCEPTED or REJECTED_FULL
silent overflow drop: False
overflow component event: typed
pending clear: typed
pending clear cancels active synthesis: False
provider pending_flush_supported changed: False
```

The concrete bounded reference queue remains outside the stable `__all__` list.
Queue-to-stage execution, active-generation handoff, active cancellation,
artifact invalidation, future-delivery suppression, and host playback remain
separate controls.
<!-- FW-RT6-6c-A-BOUNDED-PENDING-QUEUE:END -->

<!-- FW-RT6-6c-B-PENDING-ACTIVE-HANDOFF:BEGIN -->
## v6 pending-to-active voice-output handoff adoption

FW-RT6-6c Control B composes the non-stable concrete bounded queue and concrete
synthesis stage while preserving the accepted stable surfaces. The queue
protocol remains pending-only; the synthesis stage protocol remains active-only.

```text
enqueue-time SynthesisWorkId -> active SynthesisWorkId: SAME
pending item while active: False
stage busy/closed claim mutates pending FIFO: False
pending clear changes active generation: False
generation cancel support changed: False
provider hard cancel support changed: False
root-public names: 127 / UNCHANGED
```

Provider adapters continue to receive only `VoiceOutputRequest`; Framework
session/turn/generation/work identities remain orchestration-owned.
<!-- FW-RT6-6c-B-PENDING-ACTIVE-HANDOFF:END -->

<!-- FW-RT6-6d-A-TYPED-CANCEL-RESULT:BEGIN -->
## v6 typed voice-synthesis cancellation result foundation

Advanced Framework composition code using the explicitly stable
`framework.realtime_voice_output` package can distinguish cancellation request,
completion, timeout, provider hard-cancel truth, artifact invalidation, and
future-delivery suppression in one public-safe typed result.

Control A adds no new root-public name and does not change
`VoiceSynthesisStage.cancel(...)` or the provider-adapter signature.

```text
checkpoint: FW-RT6-6d Control A
baseline head: 3613056b798bd0a46ecee87a252ed5f36156a67d
status: IMPLEMENTED / AWAITING_REVIEW
exact change surface: 6 files
stable voice synthesis exports: 7 / UNCHANGED
root-public names: 127 / UNCHANGED
active cancel execution: False / DEFERRED Control B
provider hard cancel support changed: False
artifact invalidation execution: False / DEFERRED Control B
future-delivery suppression execution: False / DEFERRED Control B
provider/network/microphone/playback/real VTS execution: False
Control B: NOT_AUTHORIZED
commit / push: NOT_AUTHORIZED
```
<!-- FW-RT6-6d-A-TYPED-CANCEL-RESULT:END -->

<!-- FW-RT6-6d-B-CANCEL-INVALIDATION-ADOPTION:BEGIN -->
## v6 cooperative voice-synthesis cancellation and invalidation adoption

The stable `framework.realtime_voice_output`, `framework.voice_artifacts`, and
`framework.realtime_voice_output_queue` export sets remain unchanged. Control B
adds only an internal reference composition for Framework-owned cancellation and
does not add names to the root facade.

Framework cooperative cancellation installs a one-way future-delivery barrier
before waiting for the synchronous provider call to quiesce. The bounded wait
returns typed `COMPLETED` or `TIMED_OUT`; current provider hard cancel remains
truthfully unsupported. A provider result that arrives after cancellation is
converted to a non-audio result, and a Framework-owned generation-bound artifact
is invalidated before it can be opened again.

The concrete file artifact store gains an additive `INVALIDATED` lifecycle state
and generation invalidation operation. The stable `VoiceArtifactStore` protocol
is not expanded in this control, preserving previously accepted structural
implementations.

Late synthesis completion may be composed with the accepted internal
`RealtimeGenerationGate`. Retired generation completion is suppressed rather
than copied into the audio handoff surface. No second freshness registry is
introduced.

```text
checkpoint: FW-RT6-6d Control B
baseline head: 5e26f29847a357225a29c724c6014aa15ff1c83d
root-public names: 127 / UNCHANGED
framework.realtime_voice_output exports: 7 / UNCHANGED
framework.voice_artifacts exports: 4 / UNCHANGED
framework.realtime_voice_output_queue exports: 8 / UNCHANGED
RealtimeSession changed: False
provider adapter changed: False
host playback changed: False
Control C: NOT_AUTHORIZED
commit / push: NOT_AUTHORIZED
```
<!-- FW-RT6-6d-B-CANCEL-INVALIDATION-ADOPTION:END -->

<!-- FW-RT6-6e-A-HOST-PLAYBACK-FOUNDATION:BEGIN -->
## FW-RT6-6e Control A — host-owned playback contract

The app-facing voice-output boundary remains an artifact handoff. Generated
audio is returned to the host as `audio_url` or an opaque
`VoiceArtifactRef`; the public `VoiceOutputSession` does not become a local
audio player.

The detailed voice-output capability now distinguishes playback ownership:

```text
playback_ownership:
none | framework | host
```

The current public artifact handoff is `host`. The v6 event contract can
represent `realtime.playback_stop.requested_to_host`; an optional host
acknowledgement is a coordination fact only.

```text
host stop requested:
physical playback stop NOT IMPLIED

host acknowledgement:
physical playback stop NOT IMPLIED

artifact invalidation:
physical playback stop NOT IMPLIED
```

The legacy `tts.VoiceEngine` / `ffplay` path remains internal compatibility and
is not part of the framework root-public API. Runtime host-stop coordination is
deferred to FW-RT6-6e Control B.
<!-- FW-RT6-6e-A-HOST-PLAYBACK-FOUNDATION:END -->

<!-- FW-RT6-6e-B-HOST-PLAYBACK-ADOPTION:BEGIN -->
## FW-RT6-6e Control B — host playback coordination runtime

`RealtimeSession.flush_output()` can now emit the canonical
`PLAYBACK_STOP_REQUESTED_TO_HOST` event when the queue snapshot says playback
stop is required and the typed voice-output capability says playback is
host-owned.

This is coordination only:

```text
host stop request:
physical stop success = False

host acknowledgement:
physical stop success = False

artifact invalidation:
physical stop success = False
```

`RealtimeSession.acknowledge_host_playback_stop()` optionally records the host
response for a previously emitted request. It is idempotent for the same
turn/generation request and does not convert the response into a physical-stop
success claim.

The legacy `tts.VoiceEngine` / `ffplay` player is deprecated internal
compatibility. It remains usable by the legacy runtime during v6.0.0 but is not a
v6 public playback API and is not a capability source.
<!-- FW-RT6-6e-B-HOST-PLAYBACK-ADOPTION:END -->

<!-- FW-RT6-7a-A-VOICE-INPUT-CORRECTION:BEGIN -->
## FW-RT6-7a Control A — voice-input capability correction and correlation scaffold

The v5.4 OpenAI real-STT executor is already implemented and previously accepted.
The legacy public voice-input capability must therefore no longer report OpenAI
as `REAL_STT_NOT_IMPLEMENTED` after its explicit configuration guards pass.

Control A distinguishes implementation availability from runtime/provider
availability:

```text
OpenAI real executor implementation:
available

provider SDK/runtime availability probe:
not performed

network/provider execution:
not performed

microphone access:
not performed
```

`VoiceInputSession` also gains a stable Framework `session_id`, internal
turn/generation correlation allocation, and an additive canonical
`on_realtime_event()` scaffold. Existing mapping callbacks and existing
`VoiceInputResult` factories remain unchanged.

`VoiceInputSessionInfo.api_version` continues to use the central
`VOICE_INPUT_API_VERSION` constant. Its compatibility value remains `5.2.0` in
this control.

The normal public audio-transcription path still defaults to the mock-safe fake
adapter in Control A. Provider-neutral automatic fake/real composition is
deferred to FW-RT6-7a Control B.
<!-- FW-RT6-7a-A-VOICE-INPUT-CORRECTION:END -->

<!-- FW-RT6-7a-B-PROVIDER-NEUTRAL-COMPOSITION:BEGIN -->
## FW-RT6-7a Control B — provider-neutral default voice-input composition

`VoiceInputSession.transcribe_audio_result()` now owns default fake/real
selection when no explicit adapter is supplied.

```text
explicit adapter supplied:
existing adapter path wins

real STT not requested:
mock-safe FakeVoiceInputProviderAdapter

real STT requested but a required guard is closed:
typed unavailable / no silent fake fallback

real STT requested + provider=openai + every explicit runtime gate open:
session-owned lazy OpenAI composition
```

A normal public OpenAI flow no longer requires the host to construct
`OpenAIVoiceInputProviderAdapter`, `OpenAIVoiceInputRealClientFactory`, or
`OpenAIVoiceInputRealProviderExecutor`.

Real execution remains explicit-only. The provider-neutral session arguments
separately control provider execution, SDK import, client creation, and actual
provider execution. A private credential must be passed explicitly through
`private_credential`; `credential_env` remains capability/preflight input and
its credential value is never consumed by the runtime composition path.

The OpenAI transcription model remains an internal Framework default for this
control. Provider-specific model configuration is not required for the normal
public flow.

The normal no-real-STT configuration still uses the fake adapter. A real-STT
request that cannot run is never represented as a successful fake transcript.

FW-RT6-7b lifecycle/stage composition and FW-RT6-7c result correlation remain
separate later work. Control B does not add transcript lifecycle events, stale
generation enforcement, input abort, or correlation fields to
`VoiceInputResult`.
<!-- FW-RT6-7a-B-PROVIDER-NEUTRAL-COMPOSITION:END -->

<!-- FW-RT6-7a-C-AGGREGATE-ACCEPTANCE:BEGIN -->
## FW-RT6-7a Control C — aggregate capability/composition acceptance

The accepted public voice-input boundary now truthfully combines the Control A
capability/correlation foundation with the Control B provider-neutral default
composition:

```text
OpenAI real executor implementation available:
True

runtime/provider availability implied:
False

normal host flow constructs provider-specific Framework objects:
False

default/no-real-STT path:
mock-safe fake

real intent with a closed guard:
typed unavailable / never fake success
```

`VoiceInputSessionInfo.api_version` remains connected to
`VOICE_INPUT_API_VERSION` with compatibility value `5.2.0`. Session identity
and the canonical realtime-event callback scaffold are additive; the existing
mapping callback and `VoiceInputResult` shape remain compatible.

Private credentials are explicit runtime inputs. They are not sourced from
`credential_env`, copied into public metadata/events/results, or touched by
capability inspection. Provider-specific Framework modules remain lazy until
every explicit real-runtime gate has passed.

This aggregate does not add FW-RT6-7b stage lifecycle/transcript emission,
input abort or stale-generation rejection. It also does not add FW-RT6-7c
correlation fields to `VoiceInputResult`. Control C changes no runtime source.
<!-- FW-RT6-7a-C-AGGREGATE-ACCEPTANCE:END -->

<!-- FW-RT6-7b-A-LIFECYCLE-PRIVACY:BEGIN -->
## FW-RT6-7b Control A — voice-input lifecycle and audio privacy

`VoiceInputSession.transcribe_audio_result()` associates each host-owned audio
request with one Framework-owned turn/generation context and emits an additive
canonical lifecycle sequence through `on_realtime_event()`:

```text
VOICE_INPUT_PREFLIGHT
LISTENING_STARTED
LISTENING_COMPLETED
TRANSCRIPT_FINAL
```

The failure path ends with `VOICE_INPUT_FAILED`. Lifecycle events carry
`LifecycleEventPayload`; the final transcript carries
`TranscriptEventPayload(is_final=True)`. The existing `VoiceInputResult` shape,
factory methods and mapping callbacks are unchanged.

Public event metadata contains only the opaque `audio_id`, the provider-neutral
`source_kind`, and explicit false privacy markers. A `FILE_PATH` source value is
never copied to event metadata or payloads, and the session does not retain the
host audio source after the synchronous operation returns.

Control A does not implement input abort or generation-gate admission. Those
remain FW-RT6-7b Control B. `VoiceInputResult` correlation fields remain
FW-RT6-7c, while partial transcript/audio streaming remains P1 scope.
<!-- FW-RT6-7b-A-LIFECYCLE-PRIVACY:END -->

<!-- FW-RT6-7b-B-ABORT-STALE-GATE:BEGIN -->
## FW-RT6-7b Control B — input abort and stale-completion gate

`VoiceInputSession.abort_input()` cooperatively invalidates the active
voice-input generation. It returns `True` only for the first accepted
invalidation of an active input operation. It returns `False` when no input is
active and for a duplicate abort.

An accepted abort means only that the Framework generation is no longer
eligible to publish a completion. It does not claim that the provider request
was hard-cancelled or that host-owned audio capture physically stopped.

Every adapter completion is admitted through the session-owned generation gate
before its transcript may be emitted. An abort or a newer input operation
retires the earlier generation. A later result or exception from that retired
generation:

```text
VoiceInputResult returned to the waiting caller:
interrupted (existing result shape)

TRANSCRIPT_FINAL emitted:
False

STALE_RESULT_DROPPED emitted:
exactly once, with DiagnosticEventPayload

provider hard-cancel implied:
False
```

The current-generation success path and the Control A event order remain
unchanged. Raw audio is still not retained, and a `FILE_PATH` value is never
copied into public events or stale diagnostics.

Control B does not add correlation fields to `VoiceInputResult`, unify the
close-result contract, or claim provider cancellation. Those compatibility and
close semantics remain FW-RT6-7c. Partial transcript/audio streaming remains
P1 scope.
<!-- FW-RT6-7b-B-ABORT-STALE-GATE:END -->

<!-- FW-RT6-7b-C-AGGREGATE-ACCEPTANCE:BEGIN -->
## FW-RT6-7b Control C — aggregate voice-input stage acceptance

The accepted voice-input stage boundary combines the Control A
lifecycle/privacy foundation with the Control B abort/stale-completion gate:

```text
host-owned audio correlated to one turn/generation:
True

typed preflight/start/completed/failed/final events:
True

current generation may publish TRANSCRIPT_FINAL:
True

retired generation may publish TRANSCRIPT_FINAL:
False

raw audio retained by the session:
False

FILE_PATH value exposed publicly:
False
```

`VoiceInputSession.abort_input()` remains cooperative Framework generation
invalidation. A `True` return does not claim provider hard cancellation or
physical stopping of host-owned capture. A late result or exception is rejected
before transcript delivery and produces one typed, path-safe
`STALE_RESULT_DROPPED` diagnostic.

The existing `VoiceInputResult` factories and shape remain unchanged. Additive
result correlation, unified close rejection, and the final v5 compatibility
bridge remain FW-RT6-7c. Partial transcript/audio streaming remains P1 scope.

Control C changes no runtime source; it records aggregate acceptance and adds
the dedicated aggregate regression gate.
<!-- FW-RT6-7b-C-AGGREGATE-ACCEPTANCE:END -->

<!-- FW-RT6-7c-A-RESULT-CORRELATION:BEGIN -->
## FW-RT6-7c Control A — additive voice-input result correlation

`VoiceInputResult` now ends with three optional provider-neutral correlation
fields:

```text
session_id: SessionId | legacy string | None
turn_id: TurnId | legacy string | None
generation_id: GenerationId | serialized GenerationId | None
```

The original nine fields remain in their existing order. Existing direct
construction and every existing factory call remain valid; when no correlation
arguments are supplied, all three new fields are `None`.

Every terminal result returned by an open-session
`transcribe_audio_result()` operation carries the same Framework-owned
session/turn/generation context as its canonical realtime events. This includes
completed and non-completed adapter results as well as interrupted results for
retired generations. Correlation supplied by an adapter is replaced by the
session-owned operation context.

Framework-prefixed serialized identities are validated and normalized to their
typed public identity classes. A turn requires a session, and a generation
requires both a session and turn. Non-Framework legacy session/turn strings
remain compatible.

Control A does not change `listen_result()`, text-fallback, legacy mapping
callback payloads, or closed-session rejection behavior. Their unified v6
adapter/close bridge remains Control B. The root-public names and
`VOICE_INPUT_API_VERSION` compatibility value remain unchanged.
<!-- FW-RT6-7c-A-RESULT-CORRELATION:END -->

<!-- FW-RT6-7c-B-COMPATIBILITY-BRIDGE:BEGIN -->
## FW-RT6-7c Control B — result and callback compatibility bridge

The remaining public voice-input result paths now use the same
Framework-owned correlation model. An open-session `listen_result()` or
`text_fallback_result()` admits one turn and generation, and its terminal
`VoiceInputResult` carries the same session, turn, and generation identities as
its canonical realtime events.

Existing `on_event()` mapping callbacks are preserved as an explicit projection
from selected canonical events:

```text
listen preflight -> voice_input.started
listen failure -> voice_input.unavailable
text final -> voice_input.text_fallback
session close -> voice_input.closed
```

The projection retains the existing three-key mapping shape (`type`,
`session_type`, `payload`). Host-audio `transcribe_audio_result()` remains
mapping-callback silent, matching its accepted pre-Control-B behavior. The
canonical `on_realtime_event()` stream remains the authority for v6 event
identity, sequence, state, typed payloads, and correlation.

After `close()`, `listen_result()`, `text_fallback_result()`, and
`transcribe_audio_result()` return the same session-only `SESSION_CLOSED`
rejection. No turn or generation is admitted after close, and repeated calls do
not emit duplicate close events. The initial close produces one canonical
`SESSION_CLOSED` event and one legacy `voice_input.closed` projection.

This control does not add provider execution, network access, microphone
capture, audio streaming, or root-public names. `VOICE_INPUT_API_VERSION`
remains compatible. Aggregate FW-RT6-7c task closure and final acceptance remain
Control C work.
<!-- FW-RT6-7c-B-COMPATIBILITY-BRIDGE:END -->

<!-- FW-RT6-7c-C-AGGREGATE-ACCEPTANCE:BEGIN -->
## FW-RT6-7c Control C — aggregate result compatibility acceptance

The accepted voice-input result boundary combines the Control A additive
correlation foundation with the Control B result/callback bridge:

```text
legacy VoiceInputResult prefix and factories:
preserved

open transcribe/listen/text-fallback result correlation:
Framework-owned session / turn / generation

legacy mapping callbacks:
projected from selected canonical v6 events

post-close result operations:
one session-only CLOSED rejection; no turn/generation admission
```

Canonical realtime events remain authoritative for typed payloads, identity,
sequence and state. The existing mapping callback names and three-key shape are
retained for listen, text fallback and close. Host-audio transcription remains
mapping-callback silent, preserving its accepted compatibility behavior.

The first close emits one canonical `SESSION_CLOSED` event and one legacy
`voice_input.closed` projection. Repeated close calls and result operations
after close emit no duplicate close event.

Control C changes no runtime source. It adds the aggregate regression gate and
records acceptance without adding root-public names, changing
`VOICE_INPUT_API_VERSION`, or executing provider/network/audio/microphone work.
Motion correlation remains FW-RT6-8a, and partial transcript/audio streaming
remains deferred P1 scope.
<!-- FW-RT6-7c-C-AGGREGATE-ACCEPTANCE:END -->

<!-- FW-RT6-8a-A-MOTION-CORRELATION:BEGIN -->
## FW-RT6-8a Control A — additive motion correlation

`MotionRequest` and `MotionResult` now end with optional `turn_id` and
`generation_id` fields. Existing construction remains valid and leaves both
fields `None`. Existing `MotionRequest` factory methods accept the fields as
keyword-only arguments, and existing `MotionResult` factories copy correlation
from a supplied request while retaining their legacy defaults.

For an open `MotionSession`, every result path carries the session's existing
`SessionId` plus the request's optional turn/generation context. Mapping callback
events serialize the two new IDs as strings when present. The opaque legacy
`request_id` remains a separate string and is never promoted to `GenerationId`.

```text
MotionRequest request_id changed: False
GenerationId promoted from request_id: False
existing session_id propagation: PRESERVED
uncorrelated request/result/event: None / PRESERVED
standalone correlation identity invented: False
root-public names: 127 / UNCHANGED
Motion API version: 5.5.0 / UNCHANGED
```

This control is only the correlation/compatibility foundation. It does not add
a canonical motion callback or a separate local sequencer, because motion must
join the unified event owner rather than create a competing ordering domain.
It also leaves the accepted VTube Studio lifecycle-generation implementation
unchanged until the common stale guard is adopted in the same coordinated
control.

```text
exact change surface: 6 files
unified EventSequence bridge: DEFERRED TO CONTROL B
common stale guard / VTS suppression adoption: DEFERRED TO CONTROL B
VTS lifecycle-generation source changed: False
FW-RT6-8a task count: 0 / 5 CLOSED
Control B: NOT_AUTHORIZED
commit / push: NOT_AUTHORIZED
```
<!-- FW-RT6-8a-A-MOTION-CORRELATION:END -->

<!-- FW-RT6-8a-B-MOTION-COORDINATION:BEGIN -->
## FW-RT6-8a Control B — canonical motion event and stale-result bridge

`MotionSession.on_realtime_event(callback)` is additive to the existing
`on_event(callback)` mapping contract. The canonical callback is activated when
Framework composition binds the motion session to the unified turn's existing
event hub and generation gate. This private composition seam does not add a
root-public type, change the public factory parameters, or require a host to
construct Framework internals.

Canonical `MOTION_REQUESTED`, `MOTION_STARTED`, `MOTION_COMPLETED`, and
`MOTION_FAILED` envelopes receive their `EventSequence` from that shared hub and
use `MotionEventPayload`. They retain the motion-session `SessionId` and the
request's optional `TurnId`/`GenerationId`. The existing mapping callback still
emits its original motion vocabulary without a sequence key.

An unbound standalone session does not invent a unified owner or allocate a
local canonical sequence. Registration before binding is retained and becomes
active after the Framework supplies the one shared owner. Binding the same pair
again is idempotent; replacing either owner is rejected.

For correlated terminal results the common generation gate is authoritative.
Current results are delivered normally. Retired, unknown, or turn-mismatched
results are normalized to a correlated interrupted result and produce a typed
`STALE_RESULT_DROPPED` diagnostic. Neither the canonical nor mapping callback
receives the late completed result. The active owner is not replaced and the
motion session never starts or retires its generation.

The accepted VTube Studio lifecycle-generation check remains intact as the
transport-local close defense. Control B layers common turn freshness above it;
it does not claim provider cancellation, add a motion cancel/clear method, or
execute real VTS/network work in acceptance verification.

```text
exact change surface: 7 files
shared EventSequence continuity: PASS
typed canonical motion payload: PASS
legacy mapping callback compatibility: PASS
common stale admission: PASS
late motion completion delivered: False / PASS
standalone local canonical sequence: False / PASS
public factory signature: UNCHANGED
root-public names: 127 / UNCHANGED
Motion API version: 5.5.0 / UNCHANGED
FW-RT6-8a task count: 0 / 5 CLOSED
Control B: IMPLEMENTED / AWAITING_REVIEW
FW-RT6-8b / FW-RT6-8c: NOT_AUTHORIZED
commit / push: NOT_AUTHORIZED
```
<!-- FW-RT6-8a-B-MOTION-COORDINATION:END -->

<!-- FW-RT6-8a-C-AGGREGATE-ACCEPTANCE:BEGIN -->
## FW-RT6-8a Control C — aggregate motion correlation acceptance

The accepted motion boundary combines Control A's additive request/result
correlation with Control B's shared realtime ordering and freshness bridge:

```text
legacy MotionRequest / MotionResult prefixes and factories:
preserved

optional turn / generation correlation:
preserved through result, canonical event, and legacy mapping projection

canonical motion ordering:
existing shared RealtimeEventHub owner

terminal-result freshness:
existing shared RealtimeGenerationGate owner

late motion completion delivered:
False
```

An unbound standalone session still produces its legacy mapping events without
inventing a turn, generation, canonical event owner, or local sequence. When
Framework composition binds the session, canonical motion events use typed
`MotionEventPayload` values and the shared sequence. The public factory does not
expose the event hub or generation gate and the motion session never starts or
advances a unified generation.

Current correlated terminal results are admitted normally. Retired, unknown, or
turn-mismatched completions normalize to a correlated interrupted result and
emit `STALE_RESULT_DROPPED` plus the legacy `motion.interrupted` projection.
Neither callback surface receives a late completed event. The existing VTube
Studio lifecycle-generation guard remains transport-local defense; this
contract does not claim provider hard cancellation.

Control C changes no runtime source. It records aggregate acceptance without
adding root-public names, changing `MOTION_API_VERSION`, changing the public
factory signature, or executing pyvts/WebSocket/provider/network/audio/
microphone/real VTS work. FW-RT6-8b lifecycle hooks and FW-RT6-8c motion
cancel/clear remain not authorized.
<!-- FW-RT6-8a-C-AGGREGATE-ACCEPTANCE:END -->

<!-- FW-RT6-8b-A-MOTION-LIFECYCLE-HOOK:BEGIN -->
## FW-RT6-8b Control A — motion lifecycle extension contract

`framework.motion_lifecycle` is a stable explicit extension package for
host/plugin lifecycle-to-motion mapping. Control A defines only provider-neutral
models and a safe hook resolver; it does not add a facade method or change the
existing root-public manifest.

The hook receives one `MotionLifecycleNotification` and returns
`MotionRequest | None`. The exact signal vocabulary is:

```text
listening
thinking
speaking
interrupted
completed
failed
```

The Framework does not add terminal values to `RealtimePhase`. Notifications
retain the existing `TurnOutcome`: `completed` requires `COMPLETED`, `failed`
requires `FAILED`, and `interrupted` accepts the distinct `INTERRUPTED` or
`CANCELLED` outcomes. Transient notifications require no outcome.

Each notification carries the already accepted session, turn, generation, and
canonical source sequence. The hook owns character/product mapping and may
select any existing provider-neutral `MotionRequest`. Framework core does not
choose an expression, emotion, gesture, character, model, or provider-specific
hotkey.

An uncorrelated request is copied with the notification's turn/generation
identity. Matching correlation remains unchanged. Partial correlation,
mismatched correlation, malformed returns, and hook exceptions become a typed
public-safe failed hook result; raw exception text and objects are not retained.

```text
product-specific mapping in Framework core: False
provider-neutral hook return: MotionRequest | None
None result: SKIPPED
hook exception escapes resolver: False
conversation terminal changed by hook failure: False
unsupported motion intent channel: MotionOutcome.UNSUPPORTED
```

Hook `SKIPPED`, hook `FAILED`, and motion `UNSUPPORTED` remain distinct. Control
B must invoke terminal hooks only after terminal-registry commit and canonical
terminal publication. A hook or motion failure may affect the motion boundary,
but it cannot replace the conversation outcome, create a second turn terminal,
or advance unified generation ownership.

```text
exact change surface: 5 files
stable explicit package: framework.motion_lifecycle
root-public names: 127 / UNCHANGED
Motion API version: 5.5.0 / UNCHANGED
runtime hook adoption: DEFERRED TO CONTROL B
MotionStage execution: DEFERRED TO CONTROL B
canonical hook/motion event integration: DEFERRED TO CONTROL B
FW-RT6-8b task count: 0 / 6 CLOSED
Control B: NOT_AUTHORIZED
FW-RT6-8c motion cancel/clear: NOT_AUTHORIZED
provider/network/audio/microphone/real VTS execution: False
commit / push: NOT_AUTHORIZED
```
<!-- FW-RT6-8b-A-MOTION-LIFECYCLE-HOOK:END -->

<!-- FW-RT6-8b-B-MOTION-LIFECYCLE-ADOPTION:BEGIN -->
## FW-RT6-8b Control B — lifecycle hook facade adoption

Control B adds one method to the existing session class:

```python
session = framework.create_realtime_session(motion_stage=motion_stage)
session.set_motion_lifecycle_hook(character_motion)

# Disable future lifecycle mapping when no turn is active.
session.set_motion_lifecycle_hook(None)
```

This does not add a root-public symbol, factory argument, config field, or
provider-specific mapping. Registration is single-owner and explicit. Changing
the hook while a turn is active is rejected so one admitted turn observes one
stable mapping owner.

The hook runs after its canonical lifecycle source is published. Only a mapped
provider-neutral `MotionRequest` starts the injected `MotionStage`; `None`, hook
exceptions, invalid hook values, and hook correlation mismatch start no motion.
`TURN_REJECTED` and `SESSION_CLOSED` are excluded.

Lifecycle-driven canonical motion events use the session's shared event
sequencer and retain the source turn/generation correlation:

```text
source lifecycle event
MOTION_REQUESTED
MOTION_STARTED             # only for a usable stage
MOTION_COMPLETED | MOTION_FAILED
```

A missing stage returns typed `MotionOutcome.NOT_CONFIGURED`. Failed preflight
is typed unavailable. Stage exceptions and invalid result envelopes become a
public-safe `MotionOutcome.FAILED`; an adapter-returned
`MotionOutcome.UNSUPPORTED` remains unchanged. None of these outcomes changes
the conversation terminal.

Transient stage results pass the existing common generation gate. Terminal
motion is different: it begins after the conversation terminal is already
committed and published, is validated against that committed record, and is
emitted only as a state-neutral post-terminal motion side effect. It neither
reopens nor advances a generation and cannot emit a second conversation
terminal.

```text
exact Control B surface: 5 files
RealtimeSession.set_motion_lifecycle_hook: ADOPTED / PASS
product-specific mapping in Framework core: False / PASS
source-before-hook ordering: PASS
shared canonical sequence: PASS
common transient stale guard: PASS
late transient success delivered: False / PASS
terminal side effect changes conversation terminal: False / PASS
root-public names: 127 / UNCHANGED
Realtime API version: 5.2.0 / UNCHANGED
Motion API version: 5.5.0 / UNCHANGED
FW-RT6-8b task count: 0 / 6 CLOSED
Control B status: IMPLEMENTED / AWAITING_REVIEW
FW-RT6-8c motion cancel/clear: NOT_AUTHORIZED
provider/network/audio/microphone/real VTS execution: False
commit / push: NOT_AUTHORIZED
```
<!-- FW-RT6-8b-B-MOTION-LIFECYCLE-ADOPTION:END -->

<!-- FW-RT6-8b-C-AGGREGATE-ACCEPTANCE:BEGIN -->
## FW-RT6-8b Control C — aggregate lifecycle-to-motion acceptance

The accepted extension combines Control A's explicit provider-neutral hook
package with Control B's `RealtimeSession` adoption:

```text
host/plugin mapping owner:
MotionLifecycleHook

mapped operation:
MotionRequest through injected MotionStage

canonical ordering owner:
existing RealtimeEventHub

transient completion freshness:
existing RealtimeGenerationGate

terminal motion:
post-terminal side effect without generation reopen or terminal replacement
```

The session publishes the canonical lifecycle source before invoking the hook.
The notification retains its source sequence and existing session, turn, and
generation identity. Framework core does not choose a character, expression,
emotion, gesture, model, hotkey, or provider-specific mapping.

Hook skip/failure starts no stage. Missing or failed-preflight stages and stage
exception, malformed envelope, or correlation mismatch remain typed public-safe
motion failures. An adapter-returned `MotionOutcome.UNSUPPORTED` remains
unsupported rather than becoming a hook failure. None of these paths changes or
duplicates the conversation terminal.

Transient stage results pass the existing common generation gate. Terminal
motion begins only after terminal-registry commit and canonical terminal
publication; it is validated as a post-terminal side effect and never starts,
advances, or reopens a unified generation.

Control C changes no runtime source, root-public manifest, public factory/config
surface, or API version. Aggregate verification imports no pyvts/WebSocket SDK
and executes no provider, network, audio, microphone, or real VTS operation.

```text
Control C exact surface: 3 files
Control A focused tests: 13 / PASS
Control B focused tests: 15 / PASS
full Framework unit suite: 364 / PASS
product-specific mapping in Framework core: False / PASS
shared canonical sequence: PASS
common transient stale guard: PASS
terminal generation reopened: False / PASS
conversation terminal changed/duplicated: False / PASS
create_realtime_session signature: UNCHANGED / PASS
root-public names: 127 / UNCHANGED
Realtime API version: 5.2.0 / UNCHANGED
Motion API version: 5.5.0 / UNCHANGED
runtime source changed by Control C: False
FW-RT6-8b tasks: 6 / 6 ACCEPTED-CANDIDATE
FW-RT6-8b final acceptance sync: NOT_AUTHORIZED
FW-RT6-8c motion cancel/clear: NOT_AUTHORIZED
commit / push: NOT_AUTHORIZED
```
<!-- FW-RT6-8b-C-AGGREGATE-ACCEPTANCE:END -->

<!-- FW-RT6-8c-A-MOTION-CONTROL:BEGIN -->
## FW-RT6-8c Control A — explicit motion-control result package

Motion cancellation reach is available from the stable explicit package rather
than the Framework root:

```python
from framework.motion_control import (
    MotionControlOutcome,
    MotionControlResult,
)
```

The package contains no provider adapter and performs no runtime operation.
`MotionControlResult` represents one resolved attempt using existing
session/turn/generation/request correlation. Its fields deliberately keep two
control channels distinct:

```text
request cancel != STOP_MOTION
cancel_requested / cancel_accepted / cancel_completed
stop_motion_requested / stop_motion_supported / stop_motion_applied
future_delivery_suppressed
```

An accepted `MotionStage.cancel()` request must not be presented as provider
stop completion. `stop_motion_applied=True` is valid only when stop motion was
requested, capability reported support, and a later runtime control has proof
of application.

```text
provider stop completion inferred from cancel acceptance: False
unsupported stop applies provider motion: False
```

The existing root-public `InterruptResult` gains only an optional trailing
`motion_result` field. Existing callers receive `None`; all established fields,
constructor helpers, and aggregate outcomes retain their prior meaning.
`RealtimeMotionCapability` similarly adds only trailing
`stop_motion_supported=False`, independently of request cancellation support.

Control A does not add `cancel_motion()` to `RealtimeSession` or
`MotionSession`, does not modify a factory/config signature, and does not call
`MotionStage.cancel()`. Active/pending ownership, duplicate convergence, late
completion suppression, and whole-turn motion reach are deferred to Control B.
Final cross-stage interrupt aggregation remains FW-RT6-9a.

```text
exact Control A surface: 7 files
explicit exports: MotionControlOutcome / MotionControlResult
InterruptResult legacy prefix: 9 fields / SAME ORDER
RealtimeMotionCapability legacy prefix: 5 fields / SAME ORDER
aggregate interrupt outcome changed by Control A: False
root-public names: 127 / UNCHANGED
Realtime API version: 5.2.0 / UNCHANGED
Motion API version: 5.5.0 / UNCHANGED
runtime adoption: DEFERRED TO CONTROL B
aggregate coordinator: DEFERRED TO FW-RT6-9a
FW-RT6-8c aggregate tasks: 0 / 5 CLOSED
Control B: NOT_AUTHORIZED
provider/network/audio/microphone/real VTS execution: False
commit / push: NOT_AUTHORIZED
```
<!-- FW-RT6-8c-A-MOTION-CONTROL:END -->

<!-- FW-RT6-8c-B-MOTION-CONTROL-ADOPTION:BEGIN -->
## FW-RT6-8c Control B — interrupt motion reach

Existing `RealtimeSession.interrupt(...)` and `cancel_current_turn(...)` calls
now project motion-stage reach through the optional trailing
`InterruptResult.motion_result`. Applications do not register a new callback,
pass a new factory argument, or call a new `cancel_motion()` method.

For a current-turn, motion, or all-scope request, the session checks its one
correlated pending/active lifecycle motion. It never redirects a mismatched
turn target. Applications can distinguish:

```text
NOT_ACTIVE
ALREADY_TERMINAL
ALREADY_CLOSED
UNSUPPORTED
FAILED
REQUESTED
COMPLETED
```

The runtime invokes MotionStage.cancel outside the long session operation lock
so an in-flight stage holding that lock can cooperatively finish. Acceptance
sets a one-way late-delivery barrier: the original stage result is no longer
published as a late motion success. `cancel_accepted` and `cancel_completed`
remain separate observations.

`InterruptRequest.stop_motion=True` is also independent. The session issues a
provider-neutral `STOP_MOTION` request at most once only when the cached motion
capability reports support. `stop_motion_applied=True` requires a typed,
correlated completed stage result. A false capability, exception, unsupported
result, malformed result, or correlation mismatch always leaves it false.

Concurrent duplicate stage-control attempts share the active work owner, so
stage cancel and explicit stop execute at most once. This does not claim the
FW-RT6-9b guarantee that duplicate whole interrupt calls share one aggregate
terminal result.

Control B does not turn the existing interrupt skeleton into the Phase 9
coordinator. The aggregate interrupt outcome remains unchanged even when motion
was reached successfully. LLM, TTS, queued output, artifact invalidation,
partial completion, and timeout aggregation remain later work.

```text
exact Control B surface: 5 files
active/pending motion tracking: ADOPTED / PASS
MotionStage.cancel outside the long session operation lock: PASS
late-delivery barrier: PASS
request cancel equals STOP_MOTION: False / PASS
stop-motion unsupported overclaim: False / PASS
duplicate stage cancel/stop: SAFE / AT_MOST_ONCE
whole-turn motion reach: InterruptResult.motion_result / PASS
aggregate interrupt outcome changed: False
new public cancel_motion method: False
create_realtime_session signature: UNCHANGED
framework root-public names: 127 / UNCHANGED
Realtime API version: 5.2.0 / UNCHANGED
Motion API version: 5.5.0 / UNCHANGED
FW-RT6-8c aggregate tasks: 0 / 5 CLOSED
Control B status: IMPLEMENTED / AWAITING_REVIEW
Control C: NOT_AUTHORIZED
FW-RT6-9a: NOT_AUTHORIZED
provider/network/audio/microphone/real VTS execution: False
commit / push: NOT_AUTHORIZED
```
<!-- FW-RT6-8c-B-MOTION-CONTROL-ADOPTION:END -->


<!-- FW-RT6-8c-C-AGGREGATE-ACCEPTANCE:BEGIN -->
## FW-RT6-8c Control C — aggregate motion-control acceptance

Control C accepts the combined provider-neutral motion-control result contract
and its `RealtimeSession` runtime bridge. Applications continue to use the
existing `interrupt(...)` or `cancel_current_turn(...)` entry points and inspect
the optional trailing `InterruptResult.motion_result`; no new public
`cancel_motion()` method, factory parameter, root export, or callback is added.

One session-owned pending or active lifecycle motion provides the correlated
stage and request context. `MotionStage.cancel` runs outside the long session
operation lock. Once cancellation is accepted, a one-way late-delivery barrier
prevents the original stage call from publishing a late motion completion or
failure. Cancel request, acceptance, and actual completion remain independently
observable.

Explicit provider-neutral `STOP_MOTION` remains a separate operation. The
cached construction preflight is the capability authority, and
`stop_motion_applied=True` requires a typed, correlated
`MotionOutcome.COMPLETED` result. Unsupported capability, exceptions, malformed
or mismatched envelopes, and non-completed results never claim a provider-side
stop.

Duplicate stage cancel and provider stop execution is limited to at most once
per active work item, and a mismatched turn target cannot reach another turn's
motion. `NOT_ACTIVE`, `ALREADY_TERMINAL`, and `ALREADY_CLOSED` remain distinct
typed facts.

Control C changes no runtime source. It does not alter the existing aggregate
`InterruptResult.outcome`; LLM, TTS, queued output, artifact invalidation,
partial completion, timeouts, and whole-request duplicate convergence remain
FW-RT6-9a/FW-RT6-9b work. The five FW-RT6-8c tasks are therefore closed only as
an accepted-candidate set pending final acceptance sync.

```text
Control A: COMPLETED / VERIFIED / ACCEPTED / CLOSED
Control B: COMPLETED / VERIFIED / ACCEPTED / CLOSED
Control C: IMPLEMENTED / AWAITING_REVIEW
Control C exact surface: 3 files
focused motion-control tests: 12 + 11 / PASS
pending/active motion owner: RealtimeSession / PASS
pre-lock MotionStage.cancel: PASS
accepted cancel late-delivery barrier: PASS
stop_motion unsupported overclaim: False / PASS
duplicate cancel/stop execution: AT_MOST_ONCE / PASS
turn mismatch cancels another motion: False / PASS
whole-turn motion reach: InterruptResult.motion_result / PASS
aggregate InterruptResult outcome changed: False
new public cancel_motion method: False
standalone MotionSession public contract changed: False
framework root-public names: 127 / UNCHANGED
Realtime API version: 5.2.0 / UNCHANGED
Motion API version: 5.5.0 / UNCHANGED
runtime source changed by Control C: False
FW-RT6-8c tasks: 5 / 5 ACCEPTED-CANDIDATE
FW-RT6-8c final acceptance sync: NOT_AUTHORIZED
FW-RT6-9a aggregate interrupt: NOT_AUTHORIZED
provider/network/audio/microphone/real VTS execution: False
commit / push: NOT_AUTHORIZED
```
<!-- FW-RT6-8c-C-AGGREGATE-ACCEPTANCE:END -->

<!-- FW-RT6-9a-A-INTERRUPT-COORDINATION:BEGIN -->
## FW-RT6-9a Control A — explicit interrupt coordination models

Applications that need typed inspection of future whole-turn interrupt reach
may import the explicit package below. These names are intentionally not added
to the Framework root in Control A.

```python
from framework.interrupt_coordination import (
    InterruptAggregateOutcome,
    InterruptAggregateResult,
    InterruptSubsystem,
    InterruptSubsystemOutcome,
    InterruptSubsystemResult,
)
```

The five stable subsystem targets are text generation, TTS generation, the TTS
pending queue, audio artifacts, and motion. Each result states whether its
target was reached and separately reports cooperative cancellation, provider
hard cancellation, future-delivery suppression, and affected item count.

```text
cooperative cancel != provider hard cancel
accepted != completed
provider support != provider application
unsupported overclaim: False
```

The aggregate accepts a non-empty set containing at most one result per
subsystem. Session and turn correlation must agree. Its outcome is derived,
not trusted from a caller: all completed maps to `COMPLETED`, all timed out maps
to `TIMED_OUT`, all unsupported maps to `UNSUPPORTED`, and mixed observations
map to `PARTIAL`.

Existing root-public `InterruptRequest` gains only the optional trailing
`timeout_seconds` value. Existing root-public `InterruptResult` accepts an
optional trailing `coordination_result` projection while preserving its
accepted dataclass field inventory and legacy defaults. Control A does not
populate that projection at runtime.

The internal registry, target dispatch, stage cancellation, artifact
invalidation, bounded waiting, and final mapping to the established
`InterruptResult.outcome` are Control B work. Whole-request duplicate/race
ordering and barge-in execution remain FW-RT6-9b and FW-RT6-9c respectively.

```text
exact Control A surface: 6 files
explicit package exports: 5 / EXACT
subsystem outcomes: 8 / EXACT
aggregate outcomes: 9 / EXACT
subsystem reach observable: MODEL READY
aggregate outcome derived from subsystem results: True
partial result: PASS
unsupported overclaim: False
root-public names: 127 / UNCHANGED
Realtime API version: 5.2.0 / UNCHANGED
Motion API version: 5.5.0 / UNCHANGED
runtime adoption: DEFERRED TO CONTROL B
FW-RT6-9a aggregate tasks: 0 / 9 CLOSED
Control B: NOT_AUTHORIZED
FW-RT6-9b: NOT_AUTHORIZED
FW-RT6-9c: NOT_AUTHORIZED
provider/network/audio/microphone/real VTS execution: False
commit / push: NOT_AUTHORIZED
```
<!-- FW-RT6-9a-A-INTERRUPT-COORDINATION:END -->


<!-- FW-RT6-9a-B-INTERRUPT-COORDINATION-ADOPTION:BEGIN -->
## FW-RT6-9a Control B — runtime interrupt aggregation

The root-public facade remains unchanged. Runtime coordination is adopted
inside `RealtimeSession`, while the five typed subsystem and aggregate models
remain explicit imports from `framework.interrupt_coordination`.

One private active-stage registry owns in-flight text-generation and
voice-output calls. The private `_execute_interruptible_stage(...)` boundary
installs one correlated owner, executes the injected stage, and clears that
owner on every exit. An accepted cooperative cancel arms a permanent
late-delivery barrier for that work, so a later provider return is not delivered
by Framework.

Public request scope and additive flags resolve in deterministic subsystem
order:

```text
TEXT_GENERATION -> TTS_GENERATION -> TTS_QUEUE -> AUDIO_ARTIFACT -> MOTION
```

Stage cancellation and the accepted motion control boundary are reached
outside the long session operation lock. No stage method runs while the short
active-stage registry lock is held. Boolean cooperative cancellation uses a
bounded completion wait. `InterruptRequest.timeout_seconds` supplies the
positive request budget when present; otherwise an internal 0.25 second bound
is applied while the public field remains `None`.

TTS generation cancellation, pending queue clear, and completed artifact
invalidation remain three separate results. Each call requires its accepted
capability flag and a matching callable boundary. Provider hard-cancel support
is reported separately from actual application. Unsupported capability,
configured-but-idle work, terminal turn, closed session, timeout, malformed
result, and exception paths do not claim effects they did not observe.

The existing `MotionControlResult` is projected into the common `MOTION`
result, then `InterruptAggregateResult.from_results(...)` derives the aggregate.
Mixed outcomes therefore remain `PARTIAL`. `InterruptResult` exposes that
aggregate through the accepted trailing `coordination_result` projection while
preserving the v5.2 outer enum and legacy no-active/unknown/closed outcomes.

An accepted current-turn coordination emits the established interrupt event
sequence before the existing first-terminal registry commits
`TURN_INTERRUPTED`. Public factory parameters, root exports, event types, and
API versions do not change.

Control B intentionally defers whole-request duplicate/race convergence to
FW-RT6-9b and barge-in plan/execution to FW-RT6-9c.

```text
exact Control B surface: 5 files
active-stage registry: PRIVATE / PASS
outside the long session operation lock: PASS
bounded completion wait: PASS
late-delivery barrier: PASS
typed runtime aggregate: PASS
runtime partial result: PASS
unsupported overclaim: False
root-public names: 127 / UNCHANGED
Realtime API version: 5.2.0 / UNCHANGED
Motion API version: 5.5.0 / UNCHANGED
FW-RT6-9a aggregate tasks: 0 / 9 CLOSED
Control C: NOT_AUTHORIZED
FW-RT6-9b: NOT_AUTHORIZED
FW-RT6-9c: NOT_AUTHORIZED
provider/network/audio/microphone/real VTS execution: False
commit / push: NOT_AUTHORIZED
```
<!-- FW-RT6-9a-B-INTERRUPT-COORDINATION-ADOPTION:END -->


<!-- FW-RT6-9b-A-INTERRUPT-ORDERING:BEGIN -->
## FW-RT6-9b Control A — explicit interrupt ordering models

Applications and contract tests may inspect the future whole-request ordering
policy through an explicit import. These names are intentionally absent from
the Framework root in Control A.

```python
from framework.interrupt_ordering import (
    DEFAULT_INTERRUPT_ORDERING_POLICY,
    InterruptAdmissionOutcome,
    InterruptOrderingDecision,
    InterruptOrderingKey,
    InterruptOrderingPolicy,
    InterruptOrderingRule,
)
```

The policy does not add a public interrupt request ID. Whole-turn interruption
already converges on one session-local turn terminal, so the stable identity is
the accepted session plus the turn resolved once at admission.

```text
public interrupt request ID introduced: False
idempotency key: (session_id, resolved_turn_id)
```

The six exact rules select turn identity, owner-result replay, first terminal
reservation for completion races, first admission for close races, owner flush
before its terminal, and typed rejection of a new turn during interrupting.
Only an `OWNER` decision may execute interrupt work and reserve the terminal.
`DUPLICATE_REPLAY` must reuse the owner's terminal result and is explicitly
side-effect-free. Existing-terminal and closed decisions also claim no effect.

The intended Control B public behavior is fixed as follows:

```text
duplicate result: REPLAY OWNER TERMINAL RESULT
normal completion race: FIRST TERMINAL RESERVATION WINS
close race: FIRST ADMISSION WINS
flush race: OWNER FLUSH BEFORE TERMINAL
new turn during interrupt: TYPED REJECT
multiple turn terminal events: False
```

Control A changes neither root-public `InterruptRequest` nor `InterruptResult`.
It also changes no `RealtimeSession` source, public factory parameter, event
type, or API version. The private owner registry, duplicate wait/replay,
terminal reservation, runtime flush/close/turn admission ordering, and
deterministic fake race tests remain Control B work. The seven FW-RT6-9b tasks
therefore stay open, and FW-RT6-9c barge-in execution remains outside scope.

```text
exact Control A surface: 5 files
explicit package exports: 6 / EXACT
ordering rules: 6 / EXACT
admission outcomes: 5 / EXACT
public interrupt request ID introduced: False
idempotency key: (session_id, resolved_turn_id)
duplicate result: REPLAY OWNER TERMINAL RESULT
multiple turn terminal events: False
root-public names: 127 / UNCHANGED
Realtime API version: 5.2.0 / UNCHANGED
Motion API version: 5.5.0 / UNCHANGED
runtime adoption: DEFERRED TO CONTROL B
deterministic fake race execution: DEFERRED TO CONTROL B
FW-RT6-9b aggregate tasks: 0 / 7 CLOSED
Control B: NOT_AUTHORIZED
FW-RT6-9c: NOT_AUTHORIZED
provider/network/audio/microphone/real VTS execution: False
commit / push: NOT_AUTHORIZED
```
<!-- FW-RT6-9b-A-INTERRUPT-ORDERING:END -->

<!-- FW-RT6-9b-B-INTERRUPT-ORDERING-ADOPTION:BEGIN -->
## FW-RT6-9b Control B — ordered interrupt facade adoption

`RealtimeSession.interrupt(...)` and `cancel_current_turn(...)` now converge on
one private owner per accepted `(session_id, resolved_turn_id)` key. No public
interrupt request ID is added. The first active-turn admission reserves its
terminal before subsystem work; concurrent and later duplicates wait for and
return the exact same owner `InterruptResult` without another cancel, queue,
artifact, motion, flush, interrupt event, or turn-terminal event.

Before synchronous Framework interrupt callbacks run, the owner stores its
immutable final `InterruptResult` in the private work entry. A same-owner
reentrant `interrupt(...)` or `cancel_current_turn(...)` callback therefore
returns that exact object immediately and never waits on its own completion
event.

The reservation participates in the existing terminal registry rather than
replacing it. A normal terminal committed first remains authoritative. When
the interrupt reservation wins, a later normal terminal publication is paused
outside the long session operation lock. An accepted owner publishes the one
`TURN_INTERRUPTED` result; an unsupported or otherwise unaccepted owner releases
the reservation and allows the prepared normal terminal to publish, preventing
effect overclaim.

Close is ordered by first admission. Close admitted first preserves the
existing closed result; interrupt admitted first completes its owner result
before close finishes. An owner-requested output flush executes once before
the owner terminal. A standalone flush admitted during that work waits and,
for the same turn, reuses the owner flush result instead of repeating it.
The typed owner flush result is stored before `OUTPUT_FLUSH_REQUESTED` callback
delivery, so a same-owner reentrant `flush_output(...)` returns the stored result
without a recursive flush effect or a second flush event.

Starting a genuinely new turn while an interrupt owner is active returns the
existing typed rejected start/terminal result immediately. Its public-safe
reason is `interrupt_in_progress`, it allocates no generation, and it cannot
replace the current turn. A same-turn idempotent start remains compatible.

The public facade is otherwise unchanged: `InterruptRequest` and
`InterruptResult` retain their accepted fields, the factory signature and event
vocabulary do not grow, root-public exports remain 127, and API versions remain
5.2.0 and 5.5.0. The explicit ordering package stays lazy and non-root-public;
no provider, network, audio, microphone, or real VTS execution is introduced.

```text
exact Control B surface: 5 files
whole-request owner: RealtimeSession PRIVATE / PASS
duplicate result: EXACT OWNER OBJECT / PASS
duplicate side effects/events: False / PASS
reentrant interrupt callback: REENTRANT CALLBACK REPLAY / EXACT OWNER RESULT / PASS
reentrant interrupt callback deadlock: False / PASS
normal completion race: FIRST TERMINAL RESERVATION WINS / PASS
close race: FIRST ADMISSION WINS / PASS
flush race: OWNER FLUSH BEFORE TERMINAL / PASS
reentrant owner flush: REENTRANT OWNER FLUSH REUSE / SINGLE EFFECT / PASS
new turn during interrupt: TYPED REJECT interrupt_in_progress / PASS
multiple turn terminal events: False / PASS
root-public names: 127 / UNCHANGED
Realtime API version: 5.2.0 / UNCHANGED
Motion API version: 5.5.0 / UNCHANGED
focused Control B tests: 11 / PASS
FW-RT6-9b aggregate tasks: 0 / 7 CLOSED
Control C: NOT_AUTHORIZED
FW-RT6-9c: NOT_AUTHORIZED
commit / push: NOT_AUTHORIZED
```
<!-- FW-RT6-9b-B-INTERRUPT-ORDERING-ADOPTION:END -->


<!-- FW-RT6-9a-C-AGGREGATE-ACCEPTANCE:BEGIN -->
## FW-RT6-9a Control C — interrupt coordinator aggregate acceptance

Control C changes no runtime source. It verifies the accepted explicit
coordination models and the `RealtimeSession` runtime composition as one
provider-neutral whole-turn interrupt boundary.

The private active-stage registry remains the sole owner of in-flight text and
TTS generation calls. Public interrupt scope and additive flags resolve in the
stable order below, and no stage method executes while the long operation lock
or short registry locks are held:

```text
TEXT_GENERATION -> TTS_GENERATION -> TTS_QUEUE -> AUDIO_ARTIFACT -> MOTION
```

Text and TTS generation use cooperative stage cancellation. TTS pending queue
clear, completed artifact invalidation, and motion control remain separate
capability-gated observations. The accepted `MotionControlResult` projection is
reused; Control C adds no second motion owner or control path.

An accepted cooperative cancellation arms a one-way late-delivery barrier
before bounded completion waiting. An explicit positive
`InterruptRequest.timeout_seconds` is the request budget; otherwise the
internal 0.25 second safety bound applies while the public projection stays
`None`. Timed-out, failed, unsupported, inactive, terminal, unknown, and closed
results do not claim effects that were not observed.

`InterruptAggregateResult.from_results(...)` remains authoritative for the
aggregate. Uniform subsystem results map to their matching typed aggregate;
mixed runtime observations map to `PARTIAL`. The accepted trailing
`InterruptResult.coordination_result` exposes those facts without changing the
outer v5.2 enum, public factory, root exports, event vocabulary, or API
versions.

The nine FW-RT6-9a task checkboxes close only as aggregate
accepted-candidate work. Control C deliberately does not implement
whole-request duplicate convergence, interrupt/completion/close race ordering,
flush ordering, or new-turn-during-interrupt behavior; those remain
FW-RT6-9b. Barge-in decision/execution remains FW-RT6-9c.

```text
Control C exact surface: 3 files
runtime source changed by Control C: False
interrupt subsystems: 5 / EXACT
subsystem outcomes: 8 / EXACT
aggregate outcomes: 9 / EXACT
active-stage registry: RealtimeSession PRIVATE / PASS
stable target order: PASS
LLM/TTS/queue/artifact/motion reach: PASS
bounded completion wait: PASS
late-delivery barrier: PASS
runtime partial result: PASS
unsupported overclaim: False
root-public names: 127 / UNCHANGED
Realtime API version: 5.2.0 / UNCHANGED
Motion API version: 5.5.0 / UNCHANGED
FW-RT6-9a tasks: 9 / 9 ACCEPTED-CANDIDATE
FW-RT6-9a final acceptance sync: NOT_AUTHORIZED
FW-RT6-9b duplicate/race ordering: NOT_AUTHORIZED
FW-RT6-9c barge-in execution: NOT_AUTHORIZED
provider/network/audio/microphone/real VTS execution: False
commit / push: NOT_AUTHORIZED
```
<!-- FW-RT6-9a-C-AGGREGATE-ACCEPTANCE:END -->


<!-- FW-RT6-9b-C-AGGREGATE-ACCEPTANCE:BEGIN -->
## FW-RT6-9b Control C — interrupt ordering aggregate acceptance

Control C changes no runtime source. It verifies the accepted explicit ordering
policy, the `RealtimeSession` whole-request owner, and the reentrant corrective
as one provider-neutral interrupt-ordering boundary.

The accepted idempotency key remains `(session_id, resolved_turn_id)` and no
second public interrupt request ID is introduced. The first admission is the
sole owner of subsystem execution and terminal reservation. Concurrent and
later duplicates wait outside the operation lock and replay the exact owner
`InterruptResult` without another cancel, queue clear, artifact invalidation,
motion request, flush, interrupt event, or turn-terminal event.

The immutable owner result is prepared before synchronous Framework interrupt
callbacks. A same-owner reentrant `interrupt(...)` or
`cancel_current_turn(...)` therefore replays that exact result without waiting
on its own completion event. The typed owner flush result is likewise stored
before `OUTPUT_FLUSH_REQUESTED`; a same-owner reentrant `flush_output(...)`
reuses it with one flush effect and one flush event sequence.

Normal completion versus interrupt remains first terminal reservation wins.
Close versus interrupt remains first admission wins. An owner-requested flush
completes before the interrupt terminal, and a standalone same-turn flush
cannot repeat it. A genuinely new turn during active interrupt work receives
the existing typed rejection with public-safe reason `interrupt_in_progress`.
Unsupported work does not overclaim a terminal or physical effect.

The seven FW-RT6-9b task checkboxes close only as an aggregate
accepted-candidate set. Final `COMPLETED / VERIFIED / ACCEPTED / COMMITTED /
PUSHED / CLOSED` status remains deferred to a separately reviewed one-file
final acceptance sync. FW-RT6-9c barge-in decision/execution remains outside
this checkpoint.

```text
Control A: COMPLETED / VERIFIED / ACCEPTED / CLOSED
Control B: COMPLETED / VERIFIED / ACCEPTED / CLOSED
Control C: IMPLEMENTED / AWAITING_REVIEW
Control C exact surface: 3 files
focused interrupt-ordering tests: 12 + 11 / PASS
whole-request owner: RealtimeSession PRIVATE / PASS
idempotency key: (session_id, resolved_turn_id) / PASS
duplicate result: EXACT OWNER InterruptResult OBJECT / PASS
duplicate subsystem/flush/event effects repeated: False / PASS
same-owner interrupt callback replay: EXACT PREPARED OWNER RESULT / PASS
same-owner interrupt callback self-deadlock: False / PASS
normal completion race: FIRST TERMINAL RESERVATION WINS / PASS
close race: FIRST ADMISSION WINS / PASS
owner flush before terminal: True / PASS
same-owner reentrant flush effect count: 1 / PASS
new turn during interrupt: TYPED REJECT interrupt_in_progress / PASS
multiple turn terminal events: False / PASS
framework root-public names: 127 / UNCHANGED
Realtime API version: 5.2.0 / UNCHANGED
Motion API version: 5.5.0 / UNCHANGED
runtime source changed by Control C: False
FW-RT6-9b tasks: 7 / 7 ACCEPTED-CANDIDATE
FW-RT6-9b final acceptance sync: NOT_AUTHORIZED
FW-RT6-9c barge-in execution: NOT_AUTHORIZED
provider/network/audio/microphone/real VTS execution: False
commit / push: NOT_AUTHORIZED
```
<!-- FW-RT6-9b-C-AGGREGATE-ACCEPTANCE:END -->


<!-- FW-RT6-9c-A-BARGE-IN-CONTROL:BEGIN -->
## FW-RT6-9c Control A — explicit barge-in control planning boundary

FW-RT6-9c Control A adds the explicit-only
`framework.barge_in_control` planning package without adding a Framework root
export. The accepted `BargeInPolicy`, `BargeInDecision`, `InterruptRequest`,
`RealtimeSession` factory/signature, event vocabulary, and API versions remain
unchanged.

`build_barge_in_control_plan(...)` is a pure projection from an existing
decision plus the session's immutable capability snapshot. Its immutable
`BargeInControlPlan` distinguishes requested policy, effective policy,
supported capability, and the exact request that a later runtime adopter may
submit to the interrupt coordinator. Building or inspecting the plan performs
no control action.

The Framework does not detect a barge-in in Control A. It imports no microphone
or audio-capture runtime and makes no network, provider, TTS, motion, or VTS
call. Host code remains responsible for deciding that a user activity signal
should be evaluated, while `decide_barge_in(...)` remains separate from any
future execution method.

Capability downgrade is explicit and monotonic. A hard-cancel or turn-takeover
request with no advertised provider hard-cancel capability becomes an
effective `soft_interrupt` plan. It does not set the provider hard-cancel
planned fact. Queue flush is included only when both policy and snapshot allow
it; a flush-only policy with no queue capability becomes non-executing rather
than silently claiming a physical effect.

Control B remains responsible for `RealtimeSession` runtime adoption. It may
execute only by handing the plan's exact `coordinator_request` to the accepted
interrupt ordering/coordinator path. Control A does not add
`execute_barge_in(...)`, execute a plan, or close any FW-RT6-9c aggregate task.

```text
exact Control A surface: 5 files
stable explicit package: framework.barge_in_control
barge-in policy triggers microphone: False
microphone detection in core: False
decision != execution: True
control plan side-effect-free: True
rejected decision executes: False
unsupported flush execution: False
unsupported hard cancel effective mode: soft_interrupt
capability downgrade truthful: True
root-public names: 127 / UNCHANGED
Realtime API version: 5.2.0 / UNCHANGED
Motion API version: 5.5.0 / UNCHANGED
runtime adoption: DEFERRED TO CONTROL B
FW-RT6-9c aggregate tasks: 0 / 5 CLOSED
Control B: NOT_AUTHORIZED
FW-RT6-9d: NOT_AUTHORIZED
provider/network/audio/microphone/real VTS execution: False
commit / push: NOT_AUTHORIZED
```
<!-- FW-RT6-9c-A-BARGE-IN-CONTROL:END -->


<!-- FW-RT6-9c-B-BARGE-IN-EXECUTION:BEGIN -->
## FW-RT6-9c Control B — ordered barge-in execution facade

Control B adopts the accepted Control A plan on `RealtimeSession` through one
additive method:

```python
result = session.execute_barge_in(plan)
```

`plan` must be a `framework.barge_in_control.BargeInControlPlan` built from a
host-observed decision and the same session's immutable capability facts. The
method validates hard-cancel and queue-flush capability agreement before any
runtime action. It never acquires microphone input, detects voice activity, or
re-runs the policy decision.

If `plan.execute_interrupt` is true, the exact `coordinator_request` already
fixed by Control A is submitted to the accepted `_ordered_interrupt(...)`
owner. Control B does not translate its scope or flags, add a second execution
path, or call a subsystem directly. Existing whole-request identity,
idempotency, duplicate replay, flush ordering, terminal reservation, and close
ordering therefore remain authoritative.

If the plan has no coordinator request, `execute_barge_in(...)` returns a typed
unsupported `InterruptResult` with public-safe requested/effective/downgrade
facts. It does not emit an interrupt event, flush output, cancel a stage, stop
motion, or terminate the turn. Closed-session behavior remains the existing
typed closed result.

The accepted event vocabulary is unchanged. A normal host flow emits the
existing detected/accepted decision events first. Execution then emits the
existing interrupt sequence through the sole session sequencer, with the
single turn terminal last. Duplicate execution for the resolved turn reuses
the exact owner result and repeats no effect or event.

The public `BargeInPolicy.flush_output()` factory remains callable. Control B
corrects its name collision with the instance field so `flush_output` is a
boolean on all policy instances; default, disabled, and soft policies report
false while the flush, hard-cancel, and takeover factories retain their
accepted true values.

```text
exact Control B surface: 7 files
stable plan package: framework.barge_in_control
session execution method: execute_barge_in(plan)
decision != execution: True
exact coordinator request identity retained: True
whole-request ordered owner reused: True
duplicate subsystem/flush/event effects repeated: False
non-executing plan result: InterruptOutcome.UNSUPPORTED
capability mismatch execution: REJECTED
unsupported hard cancel effective mode: soft_interrupt
barge-in policy triggers microphone: False
new event types: 0
create_realtime_session signature: UNCHANGED
InterruptRequest / InterruptResult fields: UNCHANGED
framework root-public names: 127 / UNCHANGED
Realtime API version: 5.2.0 / UNCHANGED
Motion API version: 5.5.0 / UNCHANGED
Control B status: IMPLEMENTED / AWAITING_REVIEW
FW-RT6-9c tasklist: 0 / 5 CLOSED
FW-RT6-9c aggregate tasks: 0 / 5 CLOSED
Control C: NOT_AUTHORIZED
FW-RT6-9d: NOT_AUTHORIZED
provider/network/audio/microphone/real VTS execution: False
commit / push: NOT_AUTHORIZED
```
<!-- FW-RT6-9c-B-BARGE-IN-EXECUTION:END -->


<!-- FW-RT6-9c-C-AGGREGATE-ACCEPTANCE:BEGIN -->
## FW-RT6-9c Control C — aggregate barge-in acceptance boundary

Control C accepts the complete explicit host flow without adding another
runtime owner:

```python
decision = session.decide_barge_in(turn_id=turn_id)
plan = build_barge_in_control_plan(
    decision,
    capabilities=session.capabilities,
)
result = session.execute_barge_in(plan)
```

These remain three distinct operations. The host observes microphone or speech
activity outside Framework core and chooses when to request a decision.
`decide_barge_in(...)` applies the configured provider-neutral policy and emits
the existing decision events, but it does not interrupt, flush, cancel, stop
motion, or reserve a turn terminal. Building the immutable plan is also a
side-effect-free projection.

Execution begins only when the host explicitly submits the plan. The exact
`coordinator_request` fixed by the accepted plan is delegated to the existing
whole-request ordered interrupt owner. Duplicate execution for the resolved
session and turn therefore replays the exact owner `InterruptResult` and does
not repeat cancellation, output, motion, flush, event, or terminal effects.

Capability facts are never broadened during execution. Unsupported provider
hard cancel and turn takeover retain their truthful `soft_interrupt` downgrade.
Unsupported flush-only plans remain non-executing. A plan built from capability
facts that disagree with the executing session is rejected before effects.

Control C changes no Framework runtime source, existing test, root export,
event type, public request/result field, factory parameter, or API version. It
adds the aggregate regression gate and marks the five FW-RT6-9c tasks as
accepted candidates. Final closure remains a separate one-file acceptance sync.

```text
exact Control C surface: 3 files
decision != execution: True
decision automatically executes: False
control plan side-effect-free: True
actual execution boundary: RealtimeSession.execute_barge_in(plan)
exact coordinator request identity retained: True
whole-request ordered owner reused: True
duplicate result: EXACT OWNER InterruptResult OBJECT
duplicate subsystem/flush/event effects repeated: False
barge-in event order: DECISION BEFORE INTERRUPT BEFORE TERMINAL
multiple turn terminal events: False
microphone detection in core: False
barge-in policy triggers microphone: False
unsupported hard cancel effective mode: soft_interrupt
unsupported flush execution: False
capability mismatch execution: REJECTED
framework root-public names: 127 / UNCHANGED
Realtime API version: 5.2.0 / UNCHANGED
Motion API version: 5.5.0 / UNCHANGED
runtime source changed by Control C: False
existing tests changed by Control C: False
FW-RT6-9c tasks: 5 / 5 ACCEPTED-CANDIDATE
FW-RT6-9c final acceptance sync: NOT_AUTHORIZED
FW-RT6-9d implementation: NOT_AUTHORIZED
provider/network/audio/microphone/real VTS execution: False
commit / push: NOT_AUTHORIZED
```
<!-- FW-RT6-9c-C-AGGREGATE-ACCEPTANCE:END -->


<!-- FW-RT6-9d-A-ATOMIC-DELIVERY-INGRESS:BEGIN -->
## FW-RT6-9d Control A — atomic stale-delivery ingress

Control A extends the existing internal `RealtimeGenerationGate`; it does not
introduce a second freshness registry, event owner, callback queue, or terminal
owner. The additive internal operation is:

```python
decision = gate.apply_completion(envelope, deliver=apply_value)
```

Freshness classification and the bounded internal `deliver(value)` callback
run in the same gate lock section. If generation admission wins first, the
callback runs exactly once before a competing generation advance. If
interrupt, cancel, close, reset, terminal retirement, or a new turn wins first,
the callback is never invoked. The rejected decision retains the existing
typed `stale_reason`, optional `retired_by`, and current-generation projection.

Control A fixes the later end-to-end delivery vocabulary exercised by the
provider-free gate:

```text
text_generation_delta
voice_input_transcript
voice_output_artifact
motion_completion
```

`apply_completion(...)` reuses the accepted count-only diagnostics. It adds no
diagnostic key and changes neither `generation_diagnostics` nor
`admit_completion(...)`. Accepted application increments the existing
`accepted_completion_count`; every freshness rejection increments the existing
`stale_completion_count` and retains its exact drop reason in the returned
`GenerationAdmissionDecision`. A delivery callback failure propagates without
automatic retry and is not relabeled as stale.

The callback is an internal bounded state/publication application boundary. It
must not perform provider, network, host playback, microphone, or other
unbounded work while the freshness lock is held. Reentrant generation advance
is safe because the accepted gate already owns a reentrant lock.

Control A adds the atomic primitive and provider-free contract gate only. It
does not yet replace the current text, transcript, TTS-artifact, or motion
delivery paths. That exact runtime adoption remains Control B work, so none of
the six FW-RT6-9d aggregate task checkboxes close in Control A.

```text
checkpoint: FW-RT6-9d Control A
baseline head: 9bb6571d3c29a2c5be444cc1b6a49a3ef94225ef
exact Control A surface: 5 files
existing freshness owner reused: RealtimeGenerationGate
second generation registry introduced: False
atomic freshness check + bounded delivery: PASS
competing generation advance excluded during delivery: PASS
reentrant generation advance: PASS
retired completion delivered: False
unknown completion delivered: False
turn-mismatched completion delivered: False
stale count: EXISTING stale_completion_count
drop reason: EXISTING typed GenerationAdmissionDecision
generation diagnostics keys changed: False
admit_completion behavior changed: False
root-public names: 127 / UNCHANGED
REALTIME_API_VERSION: 5.2.0 / UNCHANGED
MOTION_API_VERSION: 5.5.0 / UNCHANGED
provider/network/audio/microphone/real VTS execution: False
FW-RT6-9d aggregate tasks: 0 / 6 CLOSED
Control A status: IMPLEMENTED / AWAITING_REVIEW
Control B runtime adoption: NOT_AUTHORIZED
FW-RT6-10a implementation: NOT_AUTHORIZED
commit / push: NOT_AUTHORIZED
```
<!-- FW-RT6-9d-A-ATOMIC-DELIVERY-INGRESS:END -->


<!-- FW-RT6-9d-B-RUNTIME-ADOPTION:BEGIN -->
## FW-RT6-9d Control B — end-to-end stale-delivery runtime adoption

Control B adopts the accepted Control A atomic ingress at the existing four
delivery owners. It adds no second generation registry, event sequencer,
terminal owner, provider owner, artifact store, or motion coordinator:

```text
text generation owner: ProviderNeutralTextGenerationStream
voice input owner: VoiceInputSession
voice output owner: CancelableProviderNeutralVoiceSynthesisStage
motion owner: MotionSession / RealtimeSession motion lifecycle
freshness owner: RealtimeGenerationGate / REUSED
```

Each owner submits its correlated value through the exact accepted vocabulary:

```python
gate.apply_completion(
    RealtimeStageCompletionEnvelope(
        turn_id=turn_id,
        generation_id=generation_id,
        stage="text_generation_delta",  # or another exact Control A label
        value=value,
    ),
    deliver=apply_bounded_owner_state,
)
```

The four exact labels are `text_generation_delta`,
`voice_input_transcript`, `voice_output_artifact`, and
`motion_completion`. `RealtimeSession._apply_stage_completion(...)` now uses
the same atomic operation, and its motion-lifecycle bridge uses the exact
`motion_completion` label. No host callback, provider call, network operation,
microphone read, playback operation, or VTube Studio operation is introduced
inside the gate callback.

The provider-neutral text stream accepts one additive optional
`generation_gate` composition argument. With the common gate, delta indexing
and completed-history accumulation occur only inside accepted application;
retired deltas close the stream before the envelope leaves `__next__` and do
not increment `delivered_delta_count`. Existing standalone streams without a
gate preserve their accepted behavior and constructor call sites.

Voice input performs atomic application after `LISTENING_COMPLETED` and before
`TRANSCRIPT_FINAL`. A reentrant abort from the listening-completed callback can
therefore retire the generation before transcript application. `close()` now
retires any in-flight voice-input generation with the existing
`session_closed` reason; a late provider callback becomes the existing typed
stale diagnostic and never emits a final transcript.

Voice synthesis applies the common gate before publishing its artifact handoff
from the stage. For a current generation, the bounded callback associates the
FW-owned artifact with that generation. For a stale generation, the public
result is replaced with the existing non-audio stale result. If the provider
already created an unbound FW artifact before returning, cleanup binds it only
to invalidate it deterministically; the stale envelope never exposes the
handoff. Existing cooperative-cancel invalidation remains unchanged.

Motion applies the result at the existing `MotionSession` completion owner
before changing motion state or publishing `MOTION_COMPLETED`. The
`RealtimeSession` motion-lifecycle bridge reuses its central atomic ingress.
Rejected motion results retain the existing interrupted result and typed stale
diagnostic without publishing a completed event.

The existing `accepted_completion_count` and `stale_completion_count` remain
the only completion counters. The exact `GenerationAdmissionDecision` retains
`stale_reason`, `retired_by`, and current-generation facts. No diagnostics key,
event type, result field, root export, factory parameter, or API version is
changed. Control B introduces no reset/recovery API; that later scope remains
FW-RT6-10a and is not authorized.

```text
checkpoint: FW-RT6-9d Control B
baseline head: d01476a02586940dc7950ae18f7c8f2e96f706fe
Control A implementation: b3fe5c29eafad281c1887dc6989627fba74f6fd0
Control A acceptance sync: d01476a02586940dc7950ae18f7c8f2e96f706fe
exact Control B surface: 10 files
existing freshness owner reused: RealtimeGenerationGate / PASS
second freshness registry introduced: False / PASS
atomic text delta application: PASS
atomic final transcript application: PASS
atomic TTS artifact handoff application: PASS
atomic motion completion application: PASS
close/new-turn/interrupt/cancel/reset stale suppression: PASS
stale count and typed drop reason retained: PASS
focused Control B tests: 14 / PASS
full Framework unit suite: 493 / PASS
root-public names: 127 / UNCHANGED
REALTIME_API_VERSION: 5.2.0 / UNCHANGED
MOTION_API_VERSION: 5.5.0 / UNCHANGED
provider/network/audio/microphone/real VTS execution: False
FW-RT6-9d aggregate tasks: 0 / 6 CLOSED
Control B status: IMPLEMENTED / AWAITING_REVIEW
Control B acceptance sync: NOT_AUTHORIZED
Control C aggregate acceptance: NOT_AUTHORIZED
FW-RT6-10a implementation: NOT_AUTHORIZED
commit / push: NOT_AUTHORIZED
```

Control B deliberately leaves all six FW-RT6-9d aggregate task checkboxes
open. Aggregate closure and final acceptance remain separately reviewed
Control C and final-sync work after an exact one-file Control B acceptance
sync is committed, pushed, and remotely verified.
<!-- FW-RT6-9d-B-RUNTIME-ADOPTION:END -->


<!-- FW-RT6-9d-C-AGGREGATE-ACCEPTANCE:BEGIN -->
## FW-RT6-9d Control C — aggregate end-to-end stale enforcement boundary

Control C accepts one freshness owner and four runtime delivery owners as the
complete provider-neutral stale-result boundary:

```text
freshness owner: RealtimeGenerationGate
text generation owner: ProviderNeutralTextGenerationStream
voice input owner: VoiceInputSession
voice output owner: CancelableProviderNeutralVoiceSynthesisStage
motion owner: MotionSession / RealtimeSession motion lifecycle
```

Every correlated runtime value is submitted through the existing atomic
application operation before it crosses its owner boundary:

```python
decision = generation_gate.apply_completion(
    RealtimeStageCompletionEnvelope(
        turn_id=turn_id,
        generation_id=generation_id,
        stage=stage,
        value=value,
    ),
    deliver=apply_bounded_owner_state,
)
```

The accepted exact stage vocabulary remains `text_generation_delta`,
`voice_input_transcript`, `voice_output_artifact`, and `motion_completion`.
Freshness classification and the bounded application callback execute under
the same reentrant gate lock. A current application therefore finishes before
a competing generation advance; when retirement wins first, the callback is
not invoked.

Text generation checks before delta indexing, delivery counting, return, and
completed-history accumulation. A retired delta closes the correlated stream
without exposing the old value. Standalone provider-neutral streams preserve
their accepted gate-less construction behavior.

Voice input checks after listening completion and before `TRANSCRIPT_FINAL`.
An abort or close that retires the in-flight generation first returns the
existing interrupted result and typed stale diagnostic without publishing the
old transcript. Provider and microphone execution remain outside the bounded
callback.

Voice output checks before publishing an FW-owned artifact handoff. Stale
results expose neither an artifact reference nor an audio URL. If provider work
already created an unbound FW artifact, suppression binds it only long enough
to invalidate it deterministically; playback and provider work remain outside
the gate.

Motion checks before changing owner state to completed or publishing
`MOTION_COMPLETED`. A retired completion retains the existing interrupted
result and typed stale diagnostic. The existing motion/event owners and the
central `RealtimeSession` ingress remain authoritative.

The existing `accepted_completion_count` and `stale_completion_count` remain
the only completion counters. `GenerationAdmissionDecision` retains the exact
`stale_reason`, `retired_by`, and current-generation facts. No host-side
generation comparison or second freshness registry is required.

Control C changes no Framework runtime source, existing test, generation
diagnostic key, event type, result field, root export, factory parameter, or
API version. It adds the aggregate regression gate and marks the six
FW-RT6-9d tasks as accepted candidates. Final closure remains a separate
one-file acceptance sync, and FW-RT6-10a recovery/reset implementation remains
not authorized.

```text
exact Control C surface: 3 files
existing freshness owner reused: RealtimeGenerationGate / PASS
second freshness registry introduced: False / PASS
atomic generation check and bounded application: PASS
four runtime delivery owners adopted: 4 / 4 / PASS
text delta late delivery: False / PASS
final transcript late delivery: False / PASS
TTS artifact late handoff: False / PASS
motion completion late publication: False / PASS
close/reset/new turn old callback drop: PASS
provider-created stale FW artifact invalidated: True / PASS
stale count and typed drop reason retained: PASS
generation diagnostics keys changed: False / PASS
framework root-public names: 127 / UNCHANGED
Realtime API version: 5.2.0 / UNCHANGED
Motion API version: 5.5.0 / UNCHANGED
runtime source changed by Control C: False
existing tests changed by Control C: False
FW-RT6-9d tasks: 6 / 6 ACCEPTED-CANDIDATE
FW-RT6-9d final acceptance sync: NOT_AUTHORIZED
FW-RT6-10a implementation: NOT_AUTHORIZED
provider/network/audio/microphone/real VTS execution: False
commit / push: NOT_AUTHORIZED
```
<!-- FW-RT6-9d-C-AGGREGATE-ACCEPTANCE:END -->


<!-- FW-RT6-10a-A-RECOVERY-CONTROL:BEGIN -->
## FW-RT6-10a Control A — explicit recovery/reset control plan

Control A reuses the existing root-public `RecoveryAction` vocabulary and
projects it into a stable explicit package without adding a second recovery
owner:

```python
from framework.recovery_control import build_recovery_control_plan

plan = build_recovery_control_plan(turn_result.recovery_action)
```

The plan is immutable and side-effect free. A recovery action, control plan,
and later runtime reset execution remain distinct operations. Control A does
not add `RealtimeSession.reset()`, advance a generation, call a provider reset,
reconnect a client, or close a session.

The exact reset scopes are `turn_only` and `session`. `reset_turn` plans a
turn-only reset; it discards active-turn provider context and in-flight stage
context while retaining the session-level boundary. `reset_session` plans a
session reset; it additionally discards provider conversation and provider
session context. Control B must retire the old generation and establish one
distinct replacement generation before any new correlated value is admitted.

`reconnect`, `close_session`, and `permanent_failure` never masquerade as
successful reset. They become `reconnect_required`, `close_required`, and
`permanently_failed` dispositions. A permanent failure also requires session
closure and cannot claim reconnect or reset execution.

`RecoveryResetResult` reserves the typed execution result contract. Applied
reset results require distinct previous/current generation IDs. Failed reset
results require a public-safe `RecoveryResetErrorCode` and cannot claim a
generation advance. Provider errors, payloads, credentials, transcripts,
paths, and raw exceptions are not retained.

```text
checkpoint: FW-RT6-10a Control A
baseline head: 48b6554d79c78af95f825639e2a68e7a2f7493b3
FW-RT6-9d final acceptance: 48b6554d79c78af95f825639e2a68e7a2f7493b3
exact Control A surface: 5 files
stable explicit package: framework.recovery_control
existing recovery vocabulary reused: RecoveryAction / PASS
turn-only reset scope: turn_only / PASS
session reset scope: session / PASS
reset planning requires generation advance: True / PASS
provider context loss: DOCUMENTED / PASS
reconnect required: TYPED / PASS
close required: TYPED / PASS
permanently failed: TYPED / PASS
reset failure result: RecoveryResetResult / TYPED / PASS
decision != execution: True / PASS
RealtimeSession.reset exists: False
runtime adoption: DEFERRED TO CONTROL B
framework root-public names: 127 / UNCHANGED
REALTIME_API_VERSION: 5.2.0 / UNCHANGED
MOTION_API_VERSION: 5.5.0 / UNCHANGED
provider/network/audio/microphone/real VTS execution: False
FW-RT6-10a aggregate tasks: 0 / 7 CLOSED
Control B implementation: NOT_AUTHORIZED
FW-RT6-10b implementation: NOT_AUTHORIZED
commit / push: NOT_AUTHORIZED
```

Control A fixes only the decision and result vocabulary. Generation retirement,
replacement generation allocation, active-turn coordination, provider-context
reset, and session method adoption remain separately reviewed Control B work.
<!-- FW-RT6-10a-A-RECOVERY-CONTROL:END -->


<!-- FW-RT6-10a-B-RECOVERY-EXECUTION:BEGIN -->
## FW-RT6-10a Control B — explicit reset execution boundary

Applications execute an accepted recovery plan explicitly:

```python
from framework.recovery_control import build_recovery_control_plan

plan = build_recovery_control_plan(turn_result.recovery_action)
result = realtime_session.reset(plan)
```

`reset()` accepts only a `RecoveryControlPlan` and returns the accepted typed
`RecoveryResetResult`. It never rebuilds or broadens the plan. Non-reset plans
return their truthful not-required, reconnect-required, close-required, or
permanently-failed outcomes without automatically reconnecting or closing.

For `turn_only` and `session`, the existing session generation gate owns the
whole reset boundary. The old active generation is retired by `reset`, one
distinct replacement is created, and old correlated completions remain stale.
An active non-terminal turn reuses its exact turn identity with the replacement
generation. After a terminal result, the replacement is reserved for the next
new turn; the terminal turn is not reopened.

Reset and completion application are serialized by the same session operation
lock. A completion admitted first finishes its bounded value application before
reset. A reset admitted first prevents the old completion from reaching its
delivery callback.

The result is typed when reset cannot run. Closed sessions return
`session_closed`; a session without a previous generation returns
`generation_mismatch`; in-flight interrupt, stage, or motion control returns
retryable `active_operation`. None can claim a generation advance. Raw provider
exceptions and private values are not exposed.

Control B emits no reset event and performs no provider, network, microphone,
audio, playback, or VTube Studio operation. Root imports remain lazy, recovery
models stay explicit-package-only, and existing public versions and factory
signatures remain unchanged.

```text
checkpoint: FW-RT6-10a Control B
baseline head: 2fe31e3c6a18f62696cd12f4f153c026d6f113a6
Control A implementation: dddcd3434bbb43be1c55c9d8a22b53d9ebddb6a0
Control A acceptance sync: 2fe31e3c6a18f62696cd12f4f153c026d6f113a6
exact Control B surface: 10 files
focused Control B recovery/reset tests: 14 / PASS
focused Control A+B recovery/reset tests: 27 / PASS
accepted FW-RT6-9d aggregate regression: 27 / PASS
full Framework unit suite: 520 / PASS
explicit execution boundary: RealtimeSession.reset(plan) / ADOPTED
exact plan object retained: True / PASS
existing freshness owner reused: RealtimeGenerationGate / PASS
second recovery/freshness owner introduced: False / PASS
active old generation retired by: reset / PASS
replacement generation count: 1 / PASS
terminal reset replacement consumed by next turn: EXACT / PASS
turn-only reset scope: turn_only / PASS
session reset scope: session / PASS
old completion after reset delivered: False / PASS
completion/reset race linearization: PASS
non-reset disposition side effects: False / PASS
closed/missing-generation/active-operation failure: TYPED / PASS
provider reset execution: False / PASS
new reset event type: False / PASS
framework root-public names: 127 / UNCHANGED
REALTIME_API_VERSION: 5.2.0 / UNCHANGED
MOTION_API_VERSION: 5.5.0 / UNCHANGED
FW-RT6-10a aggregate tasks: 0 / 7 CLOSED
Control B acceptance sync: NOT_AUTHORIZED
Control C aggregate acceptance: NOT_AUTHORIZED
FW-RT6-10b implementation: NOT_AUTHORIZED
commit / push: NOT_AUTHORIZED
```
<!-- FW-RT6-10a-B-RECOVERY-EXECUTION:END -->


<!-- FW-RT6-10a-C-AGGREGATE-ACCEPTANCE:BEGIN -->
## FW-RT6-10a Control C — aggregate recovery/reset contract

Control C accepts the combined planning and execution boundary without adding
a second recovery or generation owner. Applications continue to derive one
immutable plan from the typed terminal result and submit it explicitly:

```python
from framework.recovery_control import build_recovery_control_plan

plan = build_recovery_control_plan(turn_result.recovery_action)
reset_result = realtime_session.reset(plan)
```

The existing `RecoveryAction` remains authoritative. `none` and
`reuse_session` produce the typed `not_required` result. `reset_turn` and
`reset_session` retain the exact `turn_only` and `session` scopes.
Reset does not reinterpret reconnect, close, or permanent failure as
successful reset and does not automatically perform those later lifecycle
actions.

Turn-only reset documents loss of active-turn provider context and in-flight
stage context. Session reset additionally documents loss of provider
conversation and provider-session context. Applications must treat every
listed provider context as unavailable after the reset boundary even though
the Framework performs no provider or network reset call.

A reset advances generation by establishing exactly one distinct replacement
`GenerationId`; generation is a typed identity, not a numeric counter exposed
to applications. The sole session-owned `RealtimeGenerationGate` retires the
previous generation with `reset`. A nonterminal turn retains its turn identity
and binds the replacement generation. After a terminal turn, the replacement
is reserved and consumed by the next explicitly admitted turn.

Reset execution and correlated completion application share the existing
serialized operation boundary. If reset wins, an old completion is rejected
before its value reaches delivery. If completion wins, its bounded application
finishes before reset advances the generation. Existing stale counts, typed
drop reasons, and generation diagnostics remain authoritative.

Reset failure remains a `RecoveryResetResult` with one public-safe
`RecoveryResetErrorCode`. Missing generation context, closed-session
admission, and active-operation conflicts cannot claim generation advance.
No reset event, root export, factory parameter, result field, or API-version
change is introduced.

```text
checkpoint: FW-RT6-10a Control C aggregate acceptance candidate
baseline head: bcfb77922d219da56697430e42e21e95c3b6cd62
Control A implementation: dddcd3434bbb43be1c55c9d8a22b53d9ebddb6a0
Control A acceptance sync: 2fe31e3c6a18f62696cd12f4f153c026d6f113a6
Control B implementation: d91430aff9aba804b37f3849fc7134e1eda19c6f
Control B acceptance sync: bcfb77922d219da56697430e42e21e95c3b6cd62
Control A: COMPLETED / VERIFIED / ACCEPTED / COMMITTED / PUSHED / CLOSED
Control B: COMPLETED / VERIFIED / ACCEPTED / COMMITTED / PUSHED / CLOSED
Control C: IMPLEMENTED / AWAITING_REVIEW
Control C exact surface: 3 files
focused Control A+B recovery/reset tests: 27 / PASS
accepted FW-RT6-9d aggregate regression: 27 / PASS
full Framework unit suite: 520 / PASS
existing recovery vocabulary: RecoveryAction / REUSED / PASS
existing generation owner: RealtimeGenerationGate / REUSED / PASS
turn-only reset scope: turn_only / PASS
session reset scope: session / PASS
reset provider-context loss: DOCUMENTED / PASS
reconnect/close/permanent failure: TYPED / PASS
reset generation advance: EXACTLY 1 / PASS
old completion after reset delivered: False / PASS
completion/reset race: LINEARIZED / PASS
reset failure: TYPED / PASS
runtime source changed by Control C: False
existing tests changed by Control C: False
framework root-public names: 127 / UNCHANGED
REALTIME_API_VERSION: 5.2.0 / UNCHANGED
MOTION_API_VERSION: 5.5.0 / UNCHANGED
provider/network/audio/microphone/playback/real VTS execution: False / PASS
FW-RT6-10a tasks: 7 / 7 ACCEPTED-CANDIDATE
FW-RT6-10a final acceptance sync: NOT_AUTHORIZED
FW-RT6-10b implementation: NOT_AUTHORIZED
commit / push: NOT_AUTHORIZED
```

Control C changes no runtime source or existing test. Final closure remains a
separate one-file acceptance sync after this candidate is reviewed, committed,
pushed, and remotely verified. This candidate does not authorize FW-RT6-10b
implementation.
<!-- FW-RT6-10a-C-AGGREGATE-ACCEPTANCE:END -->


<!-- FW-RT6-10b-A-SESSION-CLOSE:BEGIN -->
## FW-RT6-10b Control A — explicit session close/dispose contract

Control A defines one stable explicit package for later adoption by every
public session:

```python
from framework.session_close import (
    SessionCleanupOutcome,
    SessionCleanupResult,
    SessionCleanupTarget,
    SessionCloseOutcome,
    SessionClosePlan,
    SessionCloseResult,
    build_session_close_plan,
)
```

`SessionClosePlan` is immutable and side-effect free. It records whether an
active turn, injected stage, provider/client, callback hub, or execution bridge
requires close handling and carries finite positive deadlines for stage,
provider/client, and bridge cleanup. Constructing a plan never closes a
session, imports or invokes a provider, emits an event, advances a generation,
or starts or stops a thread.

`SessionCleanupResult` records exactly one target and one outcome. Its outcome
is `not_required`, `completed`, `already_closed`, `timed_out`, or `failed`.
`SessionCloseResult` contains one result for each canonical target and derives
the aggregate `closed`, `already_closed`, or
`closed_with_cleanup_failures` outcome. Required targets cannot claim
`not_required`; non-required targets cannot claim execution; failed or timed
out cleanup cannot be labeled successful.

The existing public session remains the sole close execution owner. Control B
must reuse `RealtimeTerminalRegistry`, `RealtimeGenerationGate`,
`RealtimeEventHub`, and `_RealtimeExecutionBridge`; it must not add a parallel
turn registry, generation registry, callback hub, or background lifecycle
owner.

An active turn closes through the existing atomic terminal registry with
`TurnOutcome.CLOSED`. Session close produces exactly one `SESSION_CLOSED`
event. If a turn is active, the same event is its terminal close event. The
callback hub is sealed after that final delivery so no callback is retained
and no post-close active event can be accepted.

Finite cleanup deadlines are planning facts in Control A. Control B must
enforce or truthfully classify them, record provider/client and bridge results,
and confirm that the bridge stopped before reporting completed cleanup. A
cleanup timeout or failure still leaves the public session closed and is
count-observable without exposing raw exceptions or private resource data.
Repeated close produces `already_closed` and does not repeat cleanup.

Control A does not change `close()` return annotations, `dispose()` aliases,
context-manager behavior, operation-specific closed results, root exports,
factory signatures, event vocabulary, or API versions. Runtime and all five
public-session integrations remain Control B work.

```text
checkpoint: FW-RT6-10b Control A
baseline head: ffb67d8cf089cf0b9e0d0c517614517186201a17
FW-RT6-10a final acceptance: ffb67d8cf089cf0b9e0d0c517614517186201a17
exact Control A surface: 5 files
stable explicit package: framework.session_close
close execution owner: PUBLIC SESSION / REUSED
second lifecycle/close owner introduced: False / PASS
active turn terminal outcome: TurnOutcome.CLOSED / REQUIRED
SESSION_CLOSED event count: EXACTLY 1 / REQUIRED
cleanup targets and outcomes: TYPED / PASS
stage cleanup timeout: REQUIRED / NOT EXECUTED IN CONTROL A
provider/client cleanup result: TYPED / NOT EXECUTED IN CONTROL A
callback hub close: AFTER FINAL SESSION_CLOSED DELIVERY
bridge stopped confirmation: REQUIRED / NOT EXECUTED IN CONTROL A
cleanup failure reopens session: False
repeated close: already_closed / NO RE-CLEANUP
post-close operation rejection: EXISTING TYPED CONTRACT / UNCHANGED
runtime adoption: DEFERRED TO CONTROL B
framework root-public names: 127 / UNCHANGED
REALTIME_API_VERSION: 5.2.0 / UNCHANGED
MOTION_API_VERSION: 5.5.0 / UNCHANGED
provider/network/audio/microphone/playback/real VTS execution: False
FW-RT6-10b aggregate tasks: 0 / 7 CLOSED
Control B implementation: NOT_AUTHORIZED
Control C aggregate acceptance: NOT_AUTHORIZED
commit / push: NOT_AUTHORIZED
```

Control A fixes only the planning, result, and count-only diagnostic
vocabulary. Public-session adoption, active-turn close execution, bounded
cleanup, callback release, bridge shutdown reporting, and post-close runtime
coordination remain separately reviewed Control B work.
<!-- FW-RT6-10b-A-SESSION-CLOSE:END -->


<!-- FW-RT6-10b-B-SESSION-CLOSE:BEGIN -->
## FW-RT6-10b Control B — public-session close/dispose runtime adoption

Control B adopts the accepted `framework.session_close` result vocabulary in
the existing public lifecycle owner. `RealtimeSession`, `TextChatSession`,
`VoiceInputSession`, `VoiceOutputSession`, and `MotionSession` retain their
`close() -> None`, `dispose() -> None`, and context-manager behavior. Each now
exposes one read-only `last_close_result: SessionCloseResult | None`. The name
is deliberately not `close_result`, and no session-close name is exported from
the framework root.

`RealtimeSession.close()` commits an active nonterminal turn to the existing
`RealtimeTerminalRegistry` as `TurnOutcome.CLOSED`, retires its generation with
the existing `session_closed` reason, and emits exactly one correlated
`SESSION_CLOSED` event before sealing `RealtimeEventHub`. Injected stages close
concurrently beneath one finite common deadline. A synchronous external stage
that exceeds the deadline is isolated in a daemon worker and reported as
`timed_out`; its late return cannot change the immutable session result, event
hub, or callback state. Python does not forcibly terminate arbitrary external
synchronous code.

`_RealtimeExecutionBridge.shutdown()` now returns a truthful stopped boolean.
An unstarted bridge is closed without starting a worker. A started bridge is
reported `completed` only after its worker is confirmed stopped; a missed
deadline is `timed_out`. Cleanup failure never reopens the session.

Text-chat active streams and voice-input active generations carry their
existing turn/generation context into the final close event. Active callback
collections are released after final delivery, and later stream or transcript
payload delivery is suppressed. Existing compatibility-only post-close
interrupt results and the single stale voice-input drop diagnostic remain
available where earlier accepted tests require them; the retired voice-input
callback snapshot is discarded immediately after that diagnostic.

Voice output owns no persistent provider client, so its provider target is
truthfully `not_required`. Motion maps its persistent VTube Studio composition
close result to provider cleanup and separately verifies the composition bridge
thread. Motion callbacks and shared-hub subscriptions are released after its
final close delivery.

Repeated close records `already_closed`, emits no second close event, and does
not repeat stage, provider, callback-hub, or bridge cleanup. All diagnostics
remain count-only and public-safe.

```text
checkpoint: FW-RT6-10b Control B
baseline head: 6153661b3960fbfa1130b2caef39e48717ad8e80
Control A implementation: d0e977193faafbcc60e17436f4c2b5bb5547683a
Control A acceptance sync: 6153661b3960fbfa1130b2caef39e48717ad8e80
exact Control B surface: 11 files
public close owner: PUBLIC SESSION / REUSED
last close result: last_close_result / READ-ONLY / FIVE SESSIONS
active realtime terminal: TurnOutcome.CLOSED / EXISTING REGISTRY
generation retirement owner: RealtimeGenerationGate / REUSED
SESSION_CLOSED event: EXACTLY 1 / FINAL DELIVERY BEFORE HUB CLOSE
stage cleanup: PARALLEL / ONE FINITE COMMON DEADLINE
stage timeout isolation: DAEMON / LATE SESSION MUTATION FALSE
bridge completion: CONFIRMED STOP REQUIRED
provider cleanup: PERSISTENT OWNER ONLY / TRUTHFUL
callback and subscription release: AFTER FINAL DELIVERY
cleanup failure reopens session: False
repeated close: already_closed / NO RE-CLEANUP
existing post-close typed compatibility: RETAINED
root session-close exports: 0 / UNCHANGED
framework root-public names: 127 / UNCHANGED
REALTIME_API_VERSION: 5.2.0 / UNCHANGED
MOTION_API_VERSION: 5.5.0 / UNCHANGED
provider/network/audio/microphone/playback/real VTS execution: False
existing tests changed: False
docs/v600_tasklist.md changed: False
FW-RT6-10b aggregate tasks: 0 / 7 CLOSED
Control B implementation: IMPLEMENTED / AWAITING_REVIEW
Control B commit / push: NOT_AUTHORIZED
Control C aggregate acceptance: NOT_AUTHORIZED
```

This implementation candidate does not close aggregate task checkboxes and
does not authorize Control C, an acceptance sync, commit, or push.
<!-- FW-RT6-10b-B-SESSION-CLOSE:END -->


<!-- FW-RT6-10b-C-SESSION-CLOSE-ACCEPTANCE:BEGIN -->
## FW-RT6-10b Control C — close/dispose aggregate acceptance

Control C accepts the combined Control A planning vocabulary and Control B
public-session adoption as one provider-neutral close/dispose lifecycle.
`framework.session_close` remains an explicit lazy package, and the existing
public session remains the sole execution owner. No second close coordinator,
terminal registry, generation registry, callback hub, or cleanup service is
introduced.

The five public sessions keep their compatible `close() -> None`,
`dispose() -> None`, and context-manager behavior. Each exposes the immutable
read-only `last_close_result`; no ambiguous `close_result` property and no root
session-close export are added.

An active realtime turn reaches `TurnOutcome.CLOSED` exactly once through the
existing `RealtimeTerminalRegistry`, and `RealtimeGenerationGate` remains the
sole generation retirement owner. The correlated final `SESSION_CLOSED` event
is delivered once before `RealtimeEventHub` and callback collections are
sealed. Text-chat stream, voice-input generation, and motion callback state are
released after final delivery, preventing an orphaned turn or a late
host-visible result.

Injected stage cleanup runs concurrently under one finite common deadline.
Python cannot forcibly terminate arbitrary external synchronous code, so a
slow external stage is isolated by a daemon worker and reported `timed_out`.
Its late completion cannot mutate the immutable session result, callbacks, or
event hub. Framework owns no persistent non-daemon cleanup worker.

`_RealtimeExecutionBridge` cleanup is `completed` only after its worker is
confirmed stopped. Provider/client cleanup is required only for a persistent
owner and is mapped to a public-safe typed result. Voice output therefore
reports `not_required`; motion maps its persistent VTube Studio composition
and bridge results without real provider or network execution.

Cleanup failure or timeout remains truthful and never reopens a session.
Repeated close records `already_closed`, repeats no cleanup, and emits no
second final event. Existing operation-specific post-close typed rejection is
retained for realtime, text chat, voice input, voice output, and motion.
Diagnostics expose only immutable counts and safe messages, never raw
exceptions, credentials, provider payloads, transcripts, audio, private paths,
callbacks, threads, clients, or other private identities.

```text
checkpoint: FW-RT6-10b Control C aggregate acceptance candidate
baseline head: b7ae54f7a948704456ddd446f9ddc631b0d3d4ad
Control A implementation: d0e977193faafbcc60e17436f4c2b5bb5547683a
Control A acceptance sync: 6153661b3960fbfa1130b2caef39e48717ad8e80
Control B implementation: 98c6455640be1eed737478c195616b2ff12840bb
Control B acceptance sync: b7ae54f7a948704456ddd446f9ddc631b0d3d4ad
exact Control C surface: 3 files
dedicated aggregate gate: scripts/check_v600_session_close_acceptance.py
focused Control A+B session-close tests: 25 / PASS
public close owner: PUBLIC SESSION / REUSED
explicit package: framework.session_close / LAZY
public session adoption: 5 / 5 PASS
last close result: last_close_result / READ-ONLY
ambiguous close_result property: False
active realtime terminal: TurnOutcome.CLOSED / EXISTING REGISTRY
active turn orphan after close: False
generation retirement owner: RealtimeGenerationGate / REUSED
SESSION_CLOSED event: EXACTLY 1 / FINAL DELIVERY BEFORE HUB CLOSE
stage cleanup: PARALLEL / ONE FINITE COMMON DEADLINE
stage timeout isolation: DAEMON / LATE SESSION MUTATION FALSE
Framework persistent non-daemon cleanup thread added: False
bridge completion: CONFIRMED STOP REQUIRED
provider/client/bridge cleanup result: TRUTHFUL / TYPED
voice-output persistent provider target: not_required
callback and subscription release: AFTER FINAL DELIVERY
cleanup failure reopens session: False
repeated close: already_closed / NO RE-CLEANUP / NO SECOND EVENT
post-close typed rejection: RETAINED
cleanup diagnostics: COUNT_ONLY / PUBLIC_SAFE
root session-close exports: 0 / UNCHANGED
framework root-public names: 127 / UNCHANGED
REALTIME_API_VERSION: 5.2.0 / UNCHANGED
MOTION_API_VERSION: 5.5.0 / UNCHANGED
provider/network/audio/microphone/playback/real VTS execution: False
runtime source changed by Control C: False
existing tests changed by Control C: False
FW-RT6-10b tasks: 7 / 7 ACCEPTED-CANDIDATE
FW-RT6-10b final acceptance sync: NOT_AUTHORIZED
FW-RT6-10c implementation: NOT_AUTHORIZED
Control C commit / push: NOT_AUTHORIZED
```

Control C changes only this public contract, the aggregate tasklist state, and
the dedicated aggregate gate. Final closed status requires a separately
reviewed, committed, pushed, and remotely verified one-file final acceptance
sync.
<!-- FW-RT6-10b-C-SESSION-CLOSE-ACCEPTANCE:END -->


<!-- FW-RT6-10c-A-PUBLIC-DIAGNOSTICS:BEGIN -->
## FW-RT6-10c Control A — immutable public diagnostics contract

Control A defines the provider-neutral observation models in the explicit,
lazy `framework.session_diagnostics` package. It does not add a root export or
a runtime property. Runtime adoption by `RealtimeSession` is deferred to an
independently reviewed Control B.

The package exports exactly:

```python
from framework.session_diagnostics import (
    SessionDiagnosticsSnapshot,
    SessionTerminalSnapshot,
    build_session_diagnostics_snapshot,
    build_session_terminal_snapshot,
)
```

`SessionDiagnosticsSnapshot` contains only `session_id`, `state`, `phase`,
`is_closed`, paired active turn/generation IDs, queue depth, active generation
count, one redacted terminal projection, the derived last safe error code, and
stale/duplicate/overflow counts. `SessionTerminalSnapshot` contains only
session/turn/generation IDs, terminal outcome, public error code, retryability,
and recovery action.

Both types are frozen and slotted. Counts reject booleans and negative values;
active generation count is exactly zero or one. Active turn and generation IDs
must either both exist or both be absent, and a closed snapshot cannot retain
an active context. `last_safe_error_code` is derived from the redacted terminal
projection and is `none` when no terminal result exists.

The projection never retains the source `RealtimeTurnResult`. Therefore text,
transcripts, audio, artifacts, provider payloads, metadata, credentials, raw
exceptions, safe messages, private paths, callbacks, threads, clients, and
other private identities cannot enter either model or `as_dict()` output.

```text
checkpoint: FW-RT6-10c Control A
baseline head: 3fe21fd1aec9f38019e1bfadb946f3246edc7799
exact Control A surface: 5 files
explicit package: framework.session_diagnostics / LAZY
terminal model: SessionTerminalSnapshot / FROZEN / SLOTTED
session model: SessionDiagnosticsSnapshot / FROZEN / SLOTTED
terminal projection: PUBLIC-SAFE FIELDS ONLY
runtime diagnostics_snapshot property: DEFERRED_TO_CONTROL_B
existing lifecycle/counter owners: REUSED / UNCHANGED
framework root-public names: 127 / UNCHANGED
REALTIME_API_VERSION: 5.2.0 / UNCHANGED
MOTION_API_VERSION: 5.5.0 / UNCHANGED
provider/network/audio/microphone/playback/real VTS execution: False
existing tests changed: False
docs/v600_tasklist.md changed: False
FW-RT6-10c aggregate tasks: 0 / 9 CLOSED
Control A implementation: IMPLEMENTED / AWAITING_REVIEW
Control B implementation: NOT_AUTHORIZED
Control C aggregate acceptance: NOT_AUTHORIZED
Control A commit / push: NOT_AUTHORIZED
```

This contract introduces no execution owner and authorizes neither runtime
adoption, aggregate closure, tasklist synchronization, commit, nor push.
<!-- FW-RT6-10c-A-PUBLIC-DIAGNOSTICS:END -->


<!-- FW-RT6-10c-B-PUBLIC-DIAGNOSTICS:BEGIN -->
## FW-RT6-10c Control B — coherent realtime diagnostics adoption

`RealtimeSession` exposes one read-only runtime observation:

```python
snapshot = session.diagnostics_snapshot
```

Each access returns a new immutable `SessionDiagnosticsSnapshot`. It remains
available while idle, during an active turn, after a terminal result, and after
session close. No setter, root model export, callback, event, provider call, or
counter mutation is introduced.

The public session reuses its existing owners. Session ID, state, phase, and
closed state come from the session. Active turn/generation and active count
come only from `RealtimeGenerationGate`; temporary compatibility context is
not treated as active after the gate retires a generation. Queue depth comes
from the existing public TTS queue snapshot. Last terminal result and duplicate
count come from `RealtimeTerminalRegistry`; stale count comes from the
generation gate; overflow count comes from `RealtimeEventHub`.

Snapshot capture reuses `_operation_lock` and `_turn_admission_lock`. To avoid
the existing callback/interrupt lock-order inversion, the operation lock is
released whenever the turn-admission lock cannot be acquired immediately, then
the read is retried. No new lock, worker, timeout thread, diagnostics registry,
or execution owner is added. Reentrant callback reads remain supported.

The terminal result is projected through `framework.session_diagnostics` and
is never retained directly. Framework-owned serialized session/turn IDs are
normalized to their public ID types, while existing legacy host strings remain
compatible. Generation IDs remain strict. Reserved malformed `fw_*` IDs remain
rejected.

Only the thirteen established snapshot fields are exposed. Text, transcript,
audio, artifacts, queue item identity, provider payloads, metadata, safe
messages, credentials, raw exceptions, private paths, callbacks, threads,
clients, and private object identities are excluded from the model and its
`as_dict()` output.

```text
checkpoint: FW-RT6-10c Control B
baseline head: 3566ed618161b1212fb1a193cb4e27f663303863
Control A implementation: 53023cca67f0865f6454a311517889fdf26f91ab
Control A acceptance sync: 3566ed618161b1212fb1a193cb4e27f663303863
exact corrective Control B surface: 7 files
public property: RealtimeSession.diagnostics_snapshot / READ-ONLY
snapshot owner: PUBLIC REALTIME SESSION / REUSED
active identity owner: RealtimeGenerationGate / REUSED
terminal owner: RealtimeTerminalRegistry / REUSED
overflow owner: RealtimeEventHub / REUSED
capture locks: EXISTING OPERATION + TURN ADMISSION
lock-order wait while holding operation lock: False
new diagnostics lock/thread/registry: False
legacy host session/turn IDs: PRESERVED
Framework-owned IDs: NORMALIZED
last terminal projection: PUBLIC_SAFE / PASS
root diagnostics exports: 0 / UNCHANGED
framework root-public names: 127 / UNCHANGED
REALTIME_API_VERSION: 5.2.0 / UNCHANGED
MOTION_API_VERSION: 5.5.0 / UNCHANGED
provider/network/audio/microphone/playback/real VTS execution: False
Control A existing-test semantic sync: 1 file
docs/v600_tasklist.md changed: False
FW-RT6-10c aggregate tasks: 0 / 9 CLOSED
Control B implementation: IMPLEMENTED / AWAITING_REVIEW
Control B commit / push: NOT_AUTHORIZED
Control C aggregate acceptance: NOT_AUTHORIZED
```

Control B adopts runtime observation only. Aggregate task closure and Control C
remain outside this candidate.
<!-- FW-RT6-10c-B-PUBLIC-DIAGNOSTICS:END -->


<!-- FW-RT6-10c-C-PUBLIC-DIAGNOSTICS-ACCEPTANCE:BEGIN -->
## FW-RT6-10c Control C — public diagnostics aggregate acceptance

Control C accepts the combined Control A immutable model and Control B coherent
runtime observation as one provider-neutral public diagnostics contract.
`framework.session_diagnostics` remains an explicit lazy package, and the
existing public `RealtimeSession` remains the sole capture owner. No second
diagnostics model, callback, event, registry, lock, worker, service, or provider
execution path is introduced.

The package keeps exactly four exports: the frozen terminal and session
snapshots plus their two public-safe builders. Nothing is added to the
`framework` root. `RealtimeSession.diagnostics_snapshot` remains read-only and
returns a fresh immutable value on every access while idle, during an active
generation, from a reentrant terminal callback, and after session close.

The observation reuses the established authoritative owners. Active turn and
generation identity and active count come from `RealtimeGenerationGate`.
Queue depth uses only `TTSQueueState.queued_count`. Last terminal result and
duplicate count come from `RealtimeTerminalRegistry`; stale count comes from
the generation gate; overflow count comes from `RealtimeEventHub`. The safe
error code is derived from the redacted terminal projection.

Capture reuses the existing operation and turn-admission locks. If turn
admission is unavailable, it releases the operation lock, yields, and retries,
so reentrant and inverted-lock reads retain progress. No lock-order wait occurs
while holding the operation lock, and no diagnostics-specific lock, thread,
registry, timeout service, or execution owner is added.

Legacy host session and turn strings remain compatible. Framework-owned IDs
normalize through the existing public identity helpers, generation identity
remains strict, and malformed reserved `fw_*` identities remain rejected. The
snapshot and `as_dict()` contain only the thirteen established public fields.
They retain no text, transcript, audio, queue-item identity, artifact, provider
payload, metadata, safe message, credential, raw exception, filesystem path,
callback, thread, client, or private object identity.

```text
checkpoint: FW-RT6-10c Control C aggregate acceptance candidate
baseline head: 0427a5446cad52706d10396f2a91ba207eef2911
Control A implementation: 53023cca67f0865f6454a311517889fdf26f91ab
Control A acceptance sync: 3566ed618161b1212fb1a193cb4e27f663303863
Control B implementation: ba1c193f1d90e632d727b4f2697302f5f99d167d
Control B acceptance sync: 0427a5446cad52706d10396f2a91ba207eef2911
exact corrective Control C surface: 4 files
dedicated aggregate gate: scripts/check_v600_session_diagnostics_acceptance.py
focused Control A+B diagnostics tests: 25 / PASS
explicit package: framework.session_diagnostics / LAZY
explicit diagnostics exports: 4 / UNCHANGED
public property: RealtimeSession.diagnostics_snapshot / READ_ONLY
snapshot: FROZEN / FRESH_PER_READ
idle/active/terminal/closed reads: PASS
active identity/count owner: RealtimeGenerationGate / REUSED
queue depth owner: TTSQueueState.queued_count / REUSED
last terminal/duplicate owner: RealtimeTerminalRegistry / REUSED
stale owner: RealtimeGenerationGate / REUSED
overflow owner: RealtimeEventHub / REUSED
safe error: DERIVED FROM REDACTED TERMINAL
capture locks: EXISTING OPERATION + TURN ADMISSION / REUSED
lock-order wait while holding operation lock: False
reentrant callback read: PASS
new lock/thread/registry/execution owner: False
legacy host session/turn IDs: PRESERVED
Framework-owned IDs: NORMALIZED
GenerationId: STRICT
malformed reserved fw_* IDs accepted: False
private-rich runtime value retained: False
root diagnostics exports: 0 / UNCHANGED
framework root-public names: 127 / UNCHANGED
REALTIME_API_VERSION: 5.2.0 / UNCHANGED
MOTION_API_VERSION: 5.5.0 / UNCHANGED
provider/network/audio/microphone/playback/real VTS execution: False
runtime source changed by Control C: False
existing Control B test semantic sync: 1 file / TASK BOUNDARY ONLY
FW-RT6-10c tasks: 9 / 9 ACCEPTED-CANDIDATE
FW-RT6-10c final acceptance sync: NOT_AUTHORIZED
FW-RT6-10d: NOT_AUTHORIZED
Control C commit / push: NOT_AUTHORIZED
```

Control C changes no runtime source. In addition to this public contract, the
aggregate tasklist state, and the dedicated gate, it updates one accepted
Control B test only to replace the pre-Control-C `0 / 9` task boundary with the
aggregate `9 / 9 ACCEPTED-CANDIDATE` boundary. Its API-version, provider
isolation, and runtime assertions remain unchanged. Final closed status
requires a separately reviewed, committed, pushed, and remotely verified
one-file final acceptance sync.
<!-- FW-RT6-10c-C-PUBLIC-DIAGNOSTICS-ACCEPTANCE:END -->


<!-- FW-RT6-10d-A-CALLBACK-ISOLATION:BEGIN -->
## FW-RT6-10d Control A — explicit callback isolation contract

`framework.callback_isolation` is a stable explicit provider-neutral package.
It defines immutable policy models for public callbacks, legacy plugin hooks,
the existing motion lifecycle hook, and critical/non-critical realtime stage
failure. The package is lazy and adds no name to the `framework` root.

The public callback rule is isolate-and-continue. Dispatch takes a stable
registration snapshot, preserves registration order, catches each ordinary
handler exception, and continues to later callbacks. The returned immutable
count result contains no callback identity, return value, raw exception,
credential, provider payload, transcript, audio, filesystem path, thread, or
client object. Callback failure cannot become a runtime failure.

The plugin-hook rule is the same for both synchronous and asynchronous event
handlers. The motion-hook rule remains distinct: the accepted
`invoke_motion_lifecycle_hook` resolver owns typed normalization, and failure
skips mapped motion without changing the conversation result. Product-specific
mapping remains outside Framework core.

Every runtime adopter must collect callback state under its existing lock and
invoke only after releasing callback-registry, session-operation, and
turn-admission locks. The reference dispatchers own no lock or registry and are
reentrant. Existing typed reentrancy behavior—runtime-thread blocking-call
rejection, cancel support, and deferred close—remains unchanged.

Stage criticality has two exact classes:

| Stage | Default criticality | Failure effect |
|---|---|---|
| selected voice input | `critical` | fail current input operation safely |
| text generation | `critical` | fail current turn safely |
| voice output | `non_critical` | continue with degraded output |
| motion | `non_critical` | continue without replacing conversation terminal |

Both policies preserve the session and runtime. No stage failure may replace
an already committed terminal. Non-critical failure cannot erase the primary
response or manufacture a second conversation terminal.

```text
checkpoint: FW-RT6-10d Control A
baseline head: ac729f10f4875347f7b222ef55ac560ac9d76eb2
exact implementation surface: 5 files
stable explicit package: framework.callback_isolation / LAZY
explicit exports: 12
callback boundaries: public_callback / plugin_hook / motion_hook
public callback exception reaches runtime: False / CONTRACT
plugin hook exception reaches runtime: False / CONTRACT
motion hook failure starts stage: False / CONTRACT
handler ordering: STABLE SNAPSHOT
callback under session lock: False / REQUIRED
reentrant callback deadlock: False / REFERENCE_PASS
stage criticality vocabulary: critical / non_critical
critical failure closes session: False
non-critical failure changes primary terminal: False
runtime source changed by Control A: False
root-public names: 127 / UNCHANGED
REALTIME_API_VERSION: 5.2.0 / UNCHANGED
MOTION_API_VERSION: 5.5.0 / UNCHANGED
provider/network/audio/microphone/playback/real VTS execution: False
docs/v600_tasklist.md changed: False
FW-RT6-10d aggregate tasks: 0 / 6 CLOSED
Control B runtime adoption: NOT_AUTHORIZED
Control C aggregate acceptance: NOT_AUTHORIZED
commit / push: NOT_AUTHORIZED
```

Control A defines the contract and provider-free reference behavior only.
TextChat, VoiceInput, Motion, unified RealtimeSession, and legacy plugin-hook
runtime adoption remains an exact Control B review after this checkpoint is
accepted and synchronized.
<!-- FW-RT6-10d-A-CALLBACK-ISOLATION:END -->


<!-- FW-RT6-10d-B-RUNTIME-ISOLATION:BEGIN -->
## FW-RT6-10d Control B — coherent runtime callback isolation

Control B adopts the accepted `framework.callback_isolation` policy in the
existing TextChat, VoiceInput, Motion, unified RealtimeSession, and legacy
plugin-hook owners. No new public callback registry, event sequencer, runtime
thread, provider boundary, or root export is introduced.

Each public session captures one stable callback snapshot under its existing
registry lock and invokes that snapshot after releasing the registry lock.
TextChat compatibility, canonical, and state callbacks; VoiceInput canonical
and legacy callbacks; and Motion mapping callbacks isolate each ordinary
handler exception and continue to later handlers. Callback failures cannot
turn an otherwise successful text response, voice-input result, motion
projection, or previously committed realtime terminal into a runtime failure.

`RealtimeSession` continues to use the sole `RealtimeEventHub` sequencer and
subscriber registry. During synchronous delivery it temporarily releases the
actual operation lock while retaining the accepted logical operation depth.
A small condition on that same lock preserves cross-thread operation ordering;
same-thread reentrant registration, unregistration, cancellation, diagnostics,
and deferred close remain available without executing a callback under the
session lock or creating a dispatcher thread.

Legacy `core.events.emit()` snapshots the existing hook list and routes sync
and async handlers through the accepted async isolation dispatcher. Its
signature and `None` return stay unchanged. Plugin discovery, setup, start,
stop, configuration, and the existing motion-lifecycle resolver are not
changed.

Unexpected text-generation exceptions are normalized to a failed
`TextChatResult` with `critical / fail_current_operation` metadata. Unexpected
voice-output exceptions become a failed `VoiceOutputResult` with
`non_critical / continue_degraded` metadata. Existing motion failure results
carry the same non-critical policy and explicitly retain the conversation
terminal. All stage results exclude the raw exception and preserve the open
session/runtime truth.

Callback failures observed while the one final close event is dispatched are
recorded as typed callback-hub cleanup failures. The affected session remains
closed, callbacks are released, duplicate close remains idempotent, and no raw
exception or callback identity is retained by `last_close_result`.

```text
checkpoint: FW-RT6-10d Control B
baseline head: 5fd2f84b74a769d9158ca7785f98e3ea88f42a5a
exact implementation surface: 9 files
policy owner: framework.callback_isolation / REUSED
event owner: RealtimeEventHub / REUSED
public callback registries: EXISTING / REUSED
public callback failure: ISOLATED / CONTINUE
plugin sync + async hook failure: ISOLATED / CONTINUE
callback snapshot: STABLE
callback under registry lock: False
callback under RealtimeSession operation lock: False
reentrant callback deadlock: False
cross-thread operation ordering: PRESERVED
new callback/event registry: False
new dispatcher/background thread: False
critical stage failure: TYPED / CURRENT OPERATION FAILS
non-critical stage failure: TYPED / CONTINUE DEGRADED
existing terminal replacement allowed: False
close callback failure: TYPED CLEANUP FAILURE / SESSION CLOSED
raw exception/callback/thread/client identity retained: False
root isolation exports: 0 / UNCHANGED
framework root-public names: 127 / UNCHANGED
REALTIME_API_VERSION: 5.2.0 / UNCHANGED
MOTION_API_VERSION: 5.5.0 / UNCHANGED
provider/network/audio/microphone/playback/real VTS execution: False
docs/v600_tasklist.md changed: False
FW-RT6-10d aggregate tasks: 0 / 6 CLOSED
Control B implementation: IMPLEMENTED / AWAITING_REVIEW
Control C aggregate acceptance: NOT_AUTHORIZED
commit / push: NOT_AUTHORIZED
```

The exact Control B surface is `core/events.py`, these two contract documents,
the four existing session adopters, the dedicated Control B smoke gate, and its
new focused test module. `framework/callback_isolation.py`,
`framework/realtime_event_hub.py`, existing tests, `plugins/manager.py`, and
`docs/v600_tasklist.md` remain unchanged.
<!-- FW-RT6-10d-B-RUNTIME-ISOLATION:END -->


<!-- FW-RT6-10d-C-CALLBACK-ISOLATION-ACCEPTANCE:BEGIN -->
## FW-RT6-10d Control C — callback and plugin isolation aggregate acceptance

Control C accepts the combined Control A policy vocabulary and Control B
runtime adoption as one provider-neutral callback and plugin isolation
contract. `framework.callback_isolation` remains an explicit lazy package and
the sole immutable policy owner. Nothing is added to the `framework` root.

Public callback and legacy plugin-hook dispatch use stable registration
snapshots, preserve order, isolate every ordinary handler exception, and
continue later handlers. TextChat, VoiceInput, Motion, RealtimeSession, and
legacy `core.events.emit` keep their existing callback registries, signatures,
sequencing, return values, and lifecycle owners. The existing
`RealtimeEventHub` remains the sole realtime event sequencer and subscriber
owner.

Callbacks execute only after registry and session-operation locks are
released. Same-thread registration, unregistration, cancellation, diagnostics,
and deferred-close reentrancy retain progress, while cross-thread operation
ordering remains serialized. No callback dispatcher thread, second event
registry, callback service, or public lock owner is introduced.

The existing `invoke_motion_lifecycle_hook` remains the only motion-hook
resolver. A failed hook skips motion without altering the conversation
terminal. Voice input and text generation remain critical; voice output and
motion remain non-critical. Every unexpected stage failure becomes a typed,
public-safe result that preserves the session and runtime and cannot replace
an already committed terminal.

Callback failure during the single final close event remains a typed cleanup
failure while the public session stays closed, releases callbacks, and keeps
duplicate close idempotent. No public result retains a callback, return value,
raw exception, credential, provider payload, transcript, audio, private path,
thread, client, or private runtime identity.

```text
checkpoint: FW-RT6-10d Control C aggregate acceptance candidate
baseline head: 0b5faf96d2886d9372bab5a51ddc68b9da2515a3
Control A implementation: a6ffae7e035d4a6761edd2a75afc1a0e77bbd4b9
Control A acceptance sync: 5fd2f84b74a769d9158ca7785f98e3ea88f42a5a
Control B implementation: b7dfeab05a1a9e87042f9a8e960d53be6da5c5b8
Control B acceptance sync: 0b5faf96d2886d9372bab5a51ddc68b9da2515a3
exact corrective Control C surface: 5 files
dedicated aggregate gate: scripts/check_v600_callback_isolation_acceptance.py
focused Control A+B callback-isolation tests: 25 / PASS
stable explicit policy package: framework.callback_isolation / LAZY
explicit isolation exports: 12 / UNCHANGED
callback boundaries: public_callback / plugin_hook / motion_hook
public callback and plugin-hook failures: ISOLATED / CONTINUE
motion hook failure: SKIP MOTION / TERMINAL UNCHANGED
public session adopters: TextChat / VoiceInput / Motion / Realtime
legacy plugin hook adopter: core.events.emit
event sequencer owner: RealtimeEventHub / REUSED
callback snapshot: STABLE / ORDERED
callback invocation under registry/session lock: False
same-thread reentrant callback deadlock: False
cross-thread operation ordering: PRESERVED
new callback/event registry or dispatcher thread: False
critical stages: voice_input + text_generation
non-critical stages: voice_output + motion
stage failure kills session/runtime: False
stage failure replaces existing terminal: False
close callback failure: TYPED CLEANUP FAILURE / SESSION CLOSED
private identity or payload retained: False
root isolation exports: 0 / UNCHANGED
framework root-public names: 127 / UNCHANGED
REALTIME_API_VERSION: 5.2.0 / UNCHANGED
MOTION_API_VERSION: 5.5.0 / UNCHANGED
provider/network/audio/microphone/playback/real VTS execution: False
runtime source changed by Control C: False
existing Control A+B test semantic sync: 2 files / TASK BOUNDARY ONLY
FW-RT6-10d tasks: 6 / 6 ACCEPTED-CANDIDATE
FW-RT6-10d final acceptance sync: NOT_AUTHORIZED
FW-RT6-11a: NOT_AUTHORIZED
Control C commit / push: NOT_AUTHORIZED
```

Control C changes no runtime source. In addition to this public contract, the
aggregate tasklist state, and the dedicated gate, it updates one accepted
task-boundary test in each of Control A and Control B to replace the
pre-Control-C `0 / 6` task boundary with the
aggregate `6 / 6 ACCEPTED-CANDIDATE` boundary. Runtime, root-public,
API-version, provider-isolation, and privacy assertions remain unchanged.
Final closed status requires a separately reviewed, committed, pushed, and
remotely verified one-file final acceptance sync.
<!-- FW-RT6-10d-C-CALLBACK-ISOLATION-ACCEPTANCE:END -->


<!-- FW-RT6-11a-A-SESSION-COMPATIBILITY:BEGIN -->
## FW-RT6-11a Control A — explicit standalone compatibility profiles

The explicit-only `framework.session_compatibility` package freezes the v4/v5
standalone-session compatibility vocabulary before runtime adoption. It is
provider-neutral, lazy, and absent from the 127-name Framework root surface.

Each immutable `SessionCompatibilityProfile` records the public session kind,
compatibility mode, frozen contract label, reused execution owner, preservation
of legacy methods/return/event shapes and factory signature, silent warning
mode, and the fact that profile construction performs no runtime work.

```text
TextChatSession: v5_standalone / 4.0
VoiceInputSession: v5_standalone / 5.2.0
VoiceOutputSession: v5_standalone / v5.lazy_provider_adapter
MotionSession: v5_standalone / 5.5.0
RealtimeSession default: v5_skeleton / 5.2.0
RealtimeSession explicit unified request: v6_unified / 5.2.0
```

The existing public session remains the sole execution owner in every row.
For default `RealtimeSession`, the deterministic mock turn remains the v5
skeleton compatibility behavior. `on_event()` remains the canonical v6 event
stream and `on_legacy_event()` remains the exact v5 projection boundary. An
explicit unified-runtime request cannot silently execute the v5 mock fallback
when its requested runtime is unavailable.

Compatibility entry points are stable and warning-free. This includes
`VoiceOutputSession.create_output()`, `RealtimeSession.run_turn()`, all five
`dispose()` aliases, and the older TextChat/VoiceInput/Motion entry points.
Describing a method as a compatibility alias does not by itself deprecate it.

`DeprecatedMemberPolicy` is a future-facing guard. A true deprecation requires
a replacement, `DeprecationWarning`, application-call-site `stacklevel=2`, no
warning during import or construction, no removal before v7, and migration
evidence before removal. Control A registers no deprecated public member and
does not call `warnings.warn`.

Three old release-gate assertions require explicit migration evidence rather
than source rollback: the v5.1 factory gate predates the accepted keyword-only
`project_root`, the v5.1 TextChat fixture bypasses `__init__`, and the v5.2
voice-input gate predates guarded real STT. Their historical files remain
unchanged. Current VoiceOutput, Realtime, Motion, TextChat, and VoiceInput
compatibility regressions remain executable acceptance inputs.

```text
checkpoint: FW-RT6-11a Control A
baseline head: 182335063eabdd901095b4184f097e095eb7021d
exact implementation surface: 5 files
stable explicit package: framework.session_compatibility
explicit exports: 10
public-session owners replaced: False
compatibility modes: v5_standalone / v5_skeleton / v6_unified
compatibility warning: SILENT
deprecated warning category: DeprecationWarning
warning stacklevel: 2
import/construction warnings: False
migration evidence before removal: REQUIRED
historical release gates rewritten: False
runtime source changed by Control A: False
factory signatures changed by Control A: False
root compatibility exports: 0 / UNCHANGED
framework root-public names: 127 / UNCHANGED
TextChat / VoiceInput / VoiceOutput / Realtime / Motion contract labels: UNCHANGED
provider/network/audio/microphone/playback/real VTS execution: False
docs/v600_tasklist.md changed: False
FW-RT6-11a aggregate tasks: 0 / 6 CLOSED
Control B: NOT_AUTHORIZED
Control C: NOT_AUTHORIZED
FW-RT6-11b: NOT_AUTHORIZED
FW-RT6-11c: NOT_AUTHORIZED
commit / push: NOT_AUTHORIZED
```

Runtime exposure through the five sessions remains exact Control B work.
Aggregate acceptance, task closure, root-public cleanup, migration-guide/example
work, commit, and push remain separately authorized boundaries.
<!-- FW-RT6-11a-A-SESSION-COMPATIBILITY:END -->


<!-- FW-RT6-11a-B-SESSION-COMPATIBILITY-ADOPTION:BEGIN -->
## FW-RT6-11a Control B — public session compatibility-profile adoption

Control B exposes the accepted compatibility facts through five read-only
`compatibility_profile` properties on the existing public session owners:
`TextChatSession`, `VoiceInputSession`, `VoiceOutputSession`, `MotionSession`,
and `RealtimeSession`. Each property lazily imports the explicit-only
`framework.session_compatibility` package and returns an immutable canonical
`SessionCompatibilityProfile`. Importing `framework` and constructing a
session do not load that package.

The four standalone sessions always report `v5_standalone` with their frozen
contract labels. `RealtimeSession` reports `v5_skeleton` for default or
explicit-false construction. An explicit `real_runtime_enabled=True` request,
including one supplied through `RealtimeSessionConfig`, reports `v6_unified`
from the existing `_real_runtime_requested` truth. The profile does not claim
that the requested real runtime is executable. A stage binding without the
explicit request does not select unified mode, and an unavailable explicit
request does not silently fall back to a mock turn.

Profile access performs no provider, network, audio, microphone, playback,
VTube Studio, callback, event, warning, or turn work. It retains no provider
object, credential, raw payload, transcript, audio, private path, callback,
thread, client, or private runtime identity. The property remains readable
after close and returns equal immutable facts on repeated reads; object
identity is not part of the contract.

Factory signatures, session constructors, legacy methods, return shapes,
events, root exports, and all five public version labels remain unchanged.
Existing historical v5 gates remain untouched. The accepted Control A test and
source gate receive only the two-file semantic boundary sync needed to verify
the now-authorized five-owner Control B adoption.

```text
checkpoint: FW-RT6-11a Control B
baseline head: 149edb89e65409ce9c6854b39449d05e9ecfeb98
exact corrective implementation surface: 11 files
Control A implementation: cc7ba3b2a550e465e51227462a4158ebebde67fc
Control A acceptance sync: 149edb89e65409ce9c6854b39449d05e9ecfeb98
canonical profile owner: framework.session_compatibility / REUSED
public session properties: 5 / READ_ONLY
profile import: PROPERTY_ACCESS_ONLY / LAZY
standalone modes: 4 / v5_standalone
Realtime default or explicit false: v5_skeleton
Realtime explicit true: v6_unified / REQUEST TRUTH
stage binding alone selects unified: False
unavailable unified request falls back to mock: False
profile reads after close: PASS
profile equality: STABLE
profile object identity: NOT_CONTRACTED
compatibility warning: SILENT
provider/runtime execution by profile access: False
factory signatures and return shapes: UNCHANGED
framework root-public names: 127 / UNCHANGED
TextChat / VoiceInput / VoiceOutput / Realtime / Motion contract labels: UNCHANGED
Control A semantic sync: 2 files / CONTROL_B BOUNDARY ONLY
historical v5 gate rewrite: False
docs/v600_tasklist.md changed: False
FW-RT6-11a aggregate tasks: 0 / 6 CLOSED
Control B implementation: IMPLEMENTED / AWAITING_REVIEW
Control C aggregate acceptance: NOT_AUTHORIZED
FW-RT6-11b: NOT_AUTHORIZED
commit / push: NOT_AUTHORIZED
```

Control B does not close an aggregate task. Aggregate acceptance, task closure,
Control C, commit, and push remain separately authorized boundaries.
<!-- FW-RT6-11a-B-SESSION-COMPATIBILITY-ADOPTION:END -->


<!-- FW-RT6-11a-C-SESSION-COMPATIBILITY-ACCEPTANCE:BEGIN -->
## FW-RT6-11a Control C — aggregate standalone-session compatibility acceptance

Control C aggregates the accepted explicit compatibility contract and its five
public-session properties without changing runtime source. The lazy
`framework.session_compatibility` package remains the sole profile, mode,
member-status, warning-policy, and future-deprecation vocabulary. The existing
`TextChatSession`, `VoiceInputSession`, `VoiceOutputSession`, `MotionSession`,
and `RealtimeSession` remain the sole public execution and lifecycle owners.

The four standalone sessions retain `v5_standalone`. Default and explicit-false
Realtime construction retain `v5_skeleton`; an explicit true request retains
`v6_unified` request truth without claiming provider availability or silently
falling back to the deterministic mock. All five `compatibility_profile`
properties remain read-only, lazy, immutable, stable across equal reads, and
readable after close.

Compatibility remains distinct from deprecation. Every accepted v4/v5 member
stays warning-free. `DeprecatedMemberPolicy` remains policy-only: a future
deprecation requires a replacement, `DeprecationWarning`, application-call-site
`stacklevel=2`, no import/construction warning, no removal before v7, and
migration evidence before removal. Control C deprecates no field or method and
does not call `warnings.warn`.

The accepted TextChat and VoiceInput regressions and the current VoiceOutput,
Realtime, and Motion release-contract smokes remain executable acceptance
inputs. The three historical superseded assertions remain unchanged and are
covered by the migration evidence already recorded by Control A. No provider,
network, audio, microphone, playback, or real VTube Studio operation is used.

```text
checkpoint: FW-RT6-11a Control C
baseline head: f79dfa6794138654c5f89a212b32ecd7f58399af
Control A implementation: cc7ba3b2a550e465e51227462a4158ebebde67fc
Control A acceptance sync: 149edb89e65409ce9c6854b39449d05e9ecfeb98
Control B implementation: 675c4b895f424b75301a5eea5593a75e0349b661
Control B acceptance sync: f79dfa6794138654c5f89a212b32ecd7f58399af
Control A: COMPLETED / VERIFIED / ACCEPTED / COMMITTED / PUSHED / REMOTELY_VERIFIED / CLOSED
Control B: COMPLETED / VERIFIED / ACCEPTED / COMMITTED / PUSHED / REMOTELY_VERIFIED / CLOSED
Control C: IMPLEMENTED / AWAITING_REVIEW
exact corrective Control C surface: 4 files
runtime source changed by Control C: False
existing Control B test semantic sync: 1 file / TASK BOUNDARY ONLY
canonical compatibility owner: framework.session_compatibility / REUSED / PASS
public compatibility properties: 5 / READ_ONLY / LAZY / PASS
standalone modes: 4 / v5_standalone / PASS
Realtime default and explicit false: v5_skeleton / PASS
Realtime explicit true: v6_unified / REQUEST TRUTH / PASS
stage binding alone selects unified: False / PASS
unavailable unified request falls back to mock: False / PASS
profile readable after close: True / PASS
compatibility warning: SILENT / PASS
deprecated-member policy: DeprecationWarning / POLICY_ONLY / PASS
deprecated public fields or methods introduced: 0
historical release-gate files changed: False
accepted v5 compatibility regressions: PASS
provider/runtime execution during acceptance: False
root compatibility exports: 0 / UNCHANGED
framework root-public names: 127 / UNCHANGED
TEXT_CHAT_API_VERSION: 4.0 / UNCHANGED
VOICE_INPUT_API_VERSION: 5.2.0 / UNCHANGED
VOICE_OUTPUT_BOUNDARY_VERSION: v5.lazy_provider_adapter / UNCHANGED
REALTIME_API_VERSION: 5.2.0 / UNCHANGED
MOTION_API_VERSION: 5.5.0 / UNCHANGED
FW-RT6-11a tasks: 6 / 6 ACCEPTED-CANDIDATE
FW-RT6-11a final acceptance sync: NOT_AUTHORIZED
FW-RT6-11b implementation: NOT_AUTHORIZED
FW-RT6-11c implementation: NOT_AUTHORIZED
Control C commit / push: NOT_AUTHORIZED
```

This aggregate changes only this public contract, the tasklist candidate state,
the dedicated acceptance gate, and one accepted Control B task-boundary test.
It changes no runtime source, application-integration contract, Control A test,
Control A/B source gate, historical v5 gate, README, example, root export,
factory signature, return/event shape, or API version.

The six task checkboxes are acceptance candidates, not final closed status.
Final completion requires a separately reviewed, committed, pushed, and
remotely verified one-file final acceptance sync. FW-RT6-11b and FW-RT6-11c
remain outside this authorization.
<!-- FW-RT6-11a-C-SESSION-COMPATIBILITY-ACCEPTANCE:END -->


<!-- FW-RT6-11b-A-ROOT-PUBLIC-CLEANUP:BEGIN -->
## FW-RT6-11b Control A — frozen v6 root-public inventory

The v6 root-public inventory is frozen as an unordered 127-name contract. The
canonical runtime source remains `framework.public_api.PUBLIC_API_NAMES`, while
`docs/v600_root_public_api_manifest.json` is its deterministic machine-readable
projection. The projection sorts every name before serialization and records an
order-independent SHA-256 digest, so v6 conformance decisions no longer depend
on `PUBLIC_API_GROUPS` insertion order or positional `framework.__all__` slices.

The current `framework.__all__` order is retained to avoid changing observable
v5 wildcard-import behavior. Historical release gates that recorded additive
prefix positions also remain unchanged, but those positions are compatibility
evidence rather than the v6 public contract. New docs/example/export drift is
checked against the sorted manifest name set.

The inventory distinguishes 112 provider-neutral exports from 15 frozen OpenAI
voice-input compatibility exports. The OpenAI names remain lazy, root-public,
and warning-free because accepted v5.4 release gates require them. They are not
the preferred v6 application surface, and no new provider-specific root export
is allowed. Control A deliberately adds no `framework.providers` or other
stable optional-provider namespace; adding one requires a separate exact
contract and cannot silently move or remove the v5 names.

```text
checkpoint: FW-RT6-11b Control A
baseline head: 06e98b0024c2bafc1581d5e3349eae01c1929a8f
exact implementation surface: 6 files
canonical source: framework.public_api.PUBLIC_API_NAMES / REUSED
machine-readable projection: docs/v600_root_public_api_manifest.json
manifest schema: v6.root_public_api_manifest
framework root-public names: 127 / UNCHANGED
provider-neutral root exports: 112
v5 provider compatibility root exports: 15 / PRESERVED / LAZY
root-public unordered SHA-256: 4b0c5a17621879fac7bb9f82c85f1bb722ce36a46e534be1179b6ae3e985dbf0
wildcard runtime order: PRESERVED / NON-CONTRACTUAL
stable optional provider namespace: NONE / DELIBERATE
new provider-specific root exports: 0
provider compatibility deprecations: 0
factory signatures and return/event shapes: UNCHANGED
API and schema version labels: UNCHANGED
provider/network/audio/microphone/playback/real VTS execution: False
docs/v600_tasklist.md changed: False
FW-RT6-11b aggregate tasks: 0 / 6 CLOSED
Control A implementation: IMPLEMENTED / AWAITING_REVIEW
Control B: NOT_AUTHORIZED
aggregate acceptance: NOT_AUTHORIZED
FW-RT6-11c: NOT_AUTHORIZED
commit / push: NOT_AUTHORIZED
```

Control A freezes and verifies the inventory only. It does not remove a v5
compatibility export, introduce a provider namespace, change runtime behavior,
close an aggregate task, authorize Control B, or authorize commit or push.
<!-- FW-RT6-11b-A-ROOT-PUBLIC-CLEANUP:END -->


<!-- FW-RT6-11b-B-OPTIONAL-PROVIDER-NAMESPACE:BEGIN -->
## FW-RT6-11b Control B — stable optional OpenAI voice-input namespace

Control B adds the explicitly importable stable provider package
`framework.providers.openai.voice_input`. Its exact `__all__` is the same
sorted 15-name set recorded by
`framework.public_api.V5_PROVIDER_COMPATIBILITY_ROOT_EXPORTS`. The container
packages `framework.providers` and `framework.providers.openai` export no
objects of their own; consumers must select the reviewed voice-input module
explicitly.

The namespace re-exports the already accepted v5.4 adapter, injected-client,
marked-fake, guarded real-provider, policy, status, and private-credential
contracts. Each namespace object is identical to the corresponding lazy root
compatibility object. Importing the namespace may load those Framework contract
modules, but it does not import the OpenAI SDK, create a provider client, read a
credential, resolve audio, open a microphone, perform network work, or execute
a provider.

The Framework root remains the frozen unordered 127-name v6 contract. The 15
`OpenAIVoiceInput*` root names remain lazy, warning-free, and supported for the
complete v6 lifecycle; Control B neither moves nor deprecates them. New
provider-specific names remain prohibited at the root. Any later removal of a
compatibility root requires a separately reviewed deprecation contract, no
earlier than v7, plus migration evidence.

The optional namespace is an advanced compatibility and provider-integration
surface. Normal host applications continue to use the provider-neutral
session, request, result, capability, configuration, and adapter boundaries and
must not construct provider clients for the normal public flow.

```text
checkpoint: FW-RT6-11b Control B
baseline head: 644350479aa3dde264627978d555ef47a432cd3f
Control A implementation: ffaaa167aae595d315995ce307f44b24ac1ef37c
Control A acceptance sync: 644350479aa3dde264627978d555ef47a432cd3f
exact Control B implementation surface: 11 files
stable optional provider namespace: framework.providers.openai.voice_input
namespace exact exports: 15 / SAME OBJECTS AS ROOT COMPATIBILITY
namespace container exports: 0 / EXPLICIT MODULE ONLY
framework root-public names: 127 / UNCHANGED
provider-neutral root exports: 112 / UNCHANGED
v5 provider compatibility root exports: 15 / PRESERVED / LAZY / SILENT
root-public unordered SHA-256: 4b0c5a17621879fac7bb9f82c85f1bb722ce36a46e534be1179b6ae3e985dbf0
wildcard runtime order: PRESERVED / NON-CONTRACTUAL
new provider-specific root exports: 0
provider compatibility deprecations: 0
namespace import loads OpenAI SDK: False
namespace import executes provider/network/audio/microphone: False
factory signatures and return/event shapes: UNCHANGED
API and schema version labels: UNCHANGED
Control A gate/test semantic sync: 2 files / CONTROL_B BOUNDARY ONLY
historical v5.3/v5.4 gates changed: False
docs/v600_tasklist.md changed: False
FW-RT6-11b aggregate tasks: 0 / 6 CLOSED
Control A: COMPLETED / VERIFIED / ACCEPTED / CLOSED
Control B implementation: IMPLEMENTED / AWAITING_REVIEW
Control C aggregate acceptance: NOT_AUTHORIZED
FW-RT6-11c: NOT_AUTHORIZED
commit / push: NOT_AUTHORIZED
```

Control B adds no execution owner and changes no session runtime. Aggregate
acceptance, task closure, Control C, FW-RT6-11c, commit, and push remain
separately authorized boundaries.
<!-- FW-RT6-11b-B-OPTIONAL-PROVIDER-NAMESPACE:END -->


<!-- FW-RT6-11b-C-ROOT-PUBLIC-ACCEPTANCE:BEGIN -->
## FW-RT6-11b Control C — aggregate root-public cleanup acceptance

Control C accepts the combined frozen root-public inventory and stable explicit
optional-provider namespace without changing runtime source. The canonical
runtime source remains `framework.public_api.PUBLIC_API_NAMES`, and
`docs/v600_root_public_api_manifest.json` remains its deterministic sorted
machine-readable projection. Conformance compares name membership and recorded
digests, never positional `framework.__all__` slices.

The Framework root remains the unordered 127-name v6 contract: 112 preferred
provider-neutral exports plus 15 lazy, silent v5 OpenAI voice-input
compatibility exports. The current wildcard runtime order remains observable
for compatibility but is non-contractual. No root name is added, removed,
moved, or deprecated by Control C.

`framework.providers.openai.voice_input` remains the sole stable explicit
optional-provider module. It exports the same exact 15 objects as the retained
root compatibility surface. `framework.providers` and
`framework.providers.openai` remain empty containers. Importing either the root
or the explicit namespace performs no provider SDK import, client creation,
credential read, provider/network/audio/microphone/playback operation, or real
VTube Studio work.

The accepted Control A/B gates remain executable after a four-file semantic
sync limited to the Control C task boundary and status output. The dedicated
aggregate gate rechecks their 24 focused tests, the canonical manifest,
docs/examples/root-export drift, v5 compatibility regressions, provider-safe
imports, and offline wheel namespace membership.

```text
checkpoint: FW-RT6-11b Control C
baseline head: 727d999fd012731088fd3261c6e5b0e4bb161e94
Control A implementation: ffaaa167aae595d315995ce307f44b24ac1ef37c
Control A acceptance sync: 644350479aa3dde264627978d555ef47a432cd3f
Control B implementation: 6cdb08ac35f2c7f4baa0b8b2a61d8e78a33b0c02
Control B acceptance sync: 727d999fd012731088fd3261c6e5b0e4bb161e94
Control A: COMPLETED / VERIFIED / ACCEPTED / COMMITTED / PUSHED / REMOTELY_VERIFIED / CLOSED
Control B: COMPLETED / VERIFIED / ACCEPTED / COMMITTED / PUSHED / REMOTELY_VERIFIED / CLOSED
Control C: IMPLEMENTED / AWAITING_REVIEW
exact corrective Control C surface: 7 files
Control A/B gate/test semantic sync: 4 files / CONTROL_C BOUNDARY ONLY
runtime source changed by Control C: False
machine-readable manifest changed by Control C: False
application-integration contract changed by Control C: False
canonical source: framework.public_api.PUBLIC_API_NAMES / REUSED / PASS
manifest schema: v6.root_public_api_manifest / PASS
framework root-public names: 127 / UNCHANGED / PASS
provider-neutral root exports: 112 / UNCHANGED / PASS
v5 provider compatibility root exports: 15 / PRESERVED / LAZY / SILENT / PASS
root-public unordered SHA-256: 4b0c5a17621879fac7bb9f82c85f1bb722ce36a46e534be1179b6ae3e985dbf0
wildcard runtime order: PRESERVED / NON-CONTRACTUAL / PASS
stable optional provider namespace: framework.providers.openai.voice_input / PASS
namespace exact exports: 15 / ROOT OBJECT IDENTITY / PASS
namespace container exports: 0 / EXPLICIT MODULE ONLY / PASS
new provider-specific root exports: 0 / PASS
provider compatibility deprecations: 0 / PASS
docs/example/export drift: PASS
offline wheel provider-namespace membership: PASS
provider/network/audio/microphone/playback/real VTS execution: False / PASS
factory signatures and return/event shapes: UNCHANGED
API and schema version labels: UNCHANGED
FW-RT6-11b tasks: 6 / 6 ACCEPTED-CANDIDATE
FW-RT6-11b final acceptance sync: NOT_AUTHORIZED
FW-RT6-11c implementation: NOT_AUTHORIZED
Control C commit / push: NOT_AUTHORIZED
```

This exact seven-file aggregate changes only this public contract, the tasklist
candidate state, the new dedicated aggregate gate, and the accepted Control A/B
gate/test task-boundary status. It changes no runtime source, application
integration contract, machine-readable manifest, provider namespace source,
historical v5 gate, README, example, root export, signature, return/event shape,
or API version.

The six task checkboxes are acceptance candidates rather than final closed
status. Final completion requires a separately reviewed, committed, pushed,
and remotely verified one-file final acceptance sync. FW-RT6-11c remains
separately gated.
<!-- FW-RT6-11b-C-ROOT-PUBLIC-ACCEPTANCE:END -->


<!-- FW-RT6-11c-A-PUBLIC-MIGRATION:BEGIN -->
## FW-RT6-11c Control A — public migration entry points

The public v6 migration starts with the existing root-level
`create_realtime_session(...)` factory. The provider-free text-only example
uses its deterministic `v5_skeleton` compatibility path. An explicit
`real_runtime_enabled=True` request reports `v6_unified` compatibility
intent, but the current source truthfully rejects unavailable orchestration and
never silently returns mock success.

See:

- `docs/v600_v5_to_v6_session_migration.md`
- `examples/app_v600_realtime_text_only.py`
- `examples/app_v600_realtime_unavailable_fallback.py`

```text
checkpoint: FW-RT6-11c Control A
baseline head: 7f0f66b11347257ac239982c4118fe8277c2a1e3
exact implementation surface: 7 files
v5 standalone sessions retained: 4 / PASS
default realtime mode: v5_skeleton / PASS
explicit unified mode: v6_unified / REQUEST TRUTH / PASS
real unified orchestration available: False / TRUTHFUL
silent unified-to-mock fallback: False / PASS
new examples: 2 / PUBLIC ROOT IMPORT ONLY
examples import without provider credentials: PASS
runtime source changed: False
framework root-public names: 127 / UNCHANGED
provider/network/audio/microphone/playback/real VTS execution: False
docs/v600_tasklist.md changed: False
FW-RT6-11c tasks: 0 / 8 CLOSED
Control A implementation: IMPLEMENTED / AWAITING_REVIEW
Control B implementation: NOT_AUTHORIZED
aggregate acceptance: NOT_AUTHORIZED
commit / push: NOT_AUTHORIZED
```

Control A is documentation and executable-example work only. Host-captured
audio, interrupt/partial completion, local playback coordination, and motion
extension hooks remain Control B.
<!-- FW-RT6-11c-A-PUBLIC-MIGRATION:END -->


<!-- FW-RT6-11c-B-PUBLIC-EXAMPLES:BEGIN -->
## FW-RT6-11c Control B — public migration boundary examples

Control B adds four executable, provider-free examples using the existing
public Framework root:

```text
host-captured audio:
VoiceInputAudioSource opaque ID -> retained VoiceInputSession fake handoff

interrupt partial completion:
InterruptResult.coordination_result / terminal subsystem aggregation

local playback:
PLAYBACK_STOP_REQUESTED_TO_HOST -> optional host acknowledgement

motion extension:
RealtimeSession.set_motion_lifecycle_hook -> MotionRequest mapping
```

The host-audio example does not claim realtime audio chunk input. The
interrupt example uses `partial` only for mixed terminal subsystem outcomes;
partial transcript/audio streaming remains unsupported. The playback example
does not turn request or acknowledgement into physical-stop confirmation. The
motion example uses no motion stage, so mapped requests remain typed
`not_configured` side effects and never replace the conversation terminal.

```text
checkpoint: FW-RT6-11c Control B
baseline head: 5cec4e338688724ee43157b7ccbf75deb67cf70e
exact implementation surface: 9 files
new Control B examples: 4 / PROVIDER-FREE
all Control A+B examples: 6 / PUBLIC ROOT IMPORT ONLY
host audio source: opaque_id / PASS
host audio read / microphone access: False / False
interrupt aggregate outcome: partial / TERMINAL
interrupt outer compatibility outcome: not_implemented / TRUTHFUL
partial transcript or audio streaming claimed: False
provider hard cancellation claimed: False
playback ownership: host / UNCHANGED
host stop request or acknowledgement implies physical stop: False
motion mapping owner: host/plugin / UNCHANGED
motion stage configured by example: False
conversation terminal changed by motion failure: False
runtime source changed: False
framework root-public names: 127 / UNCHANGED
factory signatures and API/schema versions: UNCHANGED
provider/network/audio-read/microphone/playback/real VTS execution: False
docs/v600_tasklist.md changed: False
FW-RT6-11c tasks: 0 / 8 CLOSED
Control B implementation: IMPLEMENTED / AWAITING_REVIEW
aggregate acceptance: NOT_AUTHORIZED
commit / push: NOT_AUTHORIZED
```

The examples add no public symbol. Existing root objects, compatibility
profiles, typed results, canonical events, correlation ownership, and
host/plugin boundaries remain authoritative.
<!-- FW-RT6-11c-B-PUBLIC-EXAMPLES:END -->


<!-- FW-RT6-11c-C-MIGRATION-ACCEPTANCE:BEGIN -->
## FW-RT6-11c Control C — migration and examples aggregate acceptance

The accepted public migration surface consists of the existing v5 standalone
sessions, the existing root-level realtime factory and typed outcomes, one
canonical migration guide, and six provider-free executable examples. The
examples demonstrate application decisions without becoming Framework runtime
or public API.

```text
checkpoint: FW-RT6-11c Control C
baseline head: 69c47486f9abda234accd6838e2c78726cb5c65f
exact Control C surface: 7 files
Control A/B gate/test semantic sync: 4 files / CONTROL_C TASK BOUNDARY ONLY
dedicated aggregate gate: PASS
focused Control A+B tests: 26 / PASS
all migration examples: 6 / PROVIDER-FREE / PUBLIC ROOT ONLY / PASS
v5 standalone session support: UNCHANGED / PASS
default realtime compatibility mode: v5_skeleton / PASS
explicit unified request mode: v6_unified / TRUTHFUL
production unified orchestration available: False / TRUTHFUL
silent unified-to-mock fallback: False / PASS
host audio capture ownership: APPLICATION / UNCHANGED
local playback ownership: APPLICATION / UNCHANGED
partial transcript/audio streaming claimed: False / PASS
provider hard cancellation claimed: False / PASS
physical playback stop confirmed by acknowledgement: False / PASS
motion mapping ownership: APPLICATION_OR_PLUGIN / UNCHANGED
motion side effect replaces conversation terminal: False / PASS
framework runtime source changed by Control C: False
application-integration contract changed by Control C: False
migration guide or example changed by Control C: False
framework root-public names: 127 / UNCHANGED
factory signatures and return/event shapes: UNCHANGED
API and schema version labels: UNCHANGED
provider/network/audio-read/microphone/playback/real VTS execution: False
FW-RT6-11c tasks: 8 / 8 ACCEPTED-CANDIDATE
FW-RT6-11c final acceptance sync: NOT_AUTHORIZED
FW-RT6-12a exact contract review: NOT_AUTHORIZED
Control C commit / push: NOT_AUTHORIZED
```

Control C adds no capability. It verifies that application-owned capture,
playback, fallback, and motion choices remain explicit while Framework results
remain typed and truthful. `partial` stays a terminal coordination aggregate;
it is not a streaming transcript or audio contract. Host acknowledgement stays
a receipt observation and does not certify a physical media-engine stop.

This exact seven-file aggregate changes only this public contract, the tasklist
candidate state, the new aggregate gate, and the accepted Control A/B gate/test
task-boundary status. It changes no runtime source, application-integration
contract, migration guide, example, root export, signature, return/event shape,
provider namespace, README, or API/schema version.

The eight task checkboxes are acceptance-candidates rather than final CLOSED
status. Final completion requires a separately reviewed, committed, pushed,
and remotely verified one-file final acceptance sync. FW-RT6-12a remains
separately gated.
<!-- FW-RT6-11c-C-MIGRATION-ACCEPTANCE:END -->


<!-- FW-RT6-12a-A-PUBLIC-AUDIO-CHUNK:BEGIN -->
## FW-RT6-12a Control A — public audio chunk vocabulary

The provider-neutral public audio-chunk contract is available from the stable
explicit namespace `framework.voice_input_streaming`. The frozen Framework
root remains exactly 127 names; applications opt into the new P1 vocabulary
with an explicit module import.

The contract defines stream configuration, ordered non-empty chunks,
end-of-input, out-of-band abort, truthful format/size/duration capability, and
typed operation acknowledgement/rejection data. Sequence numbers start at zero
and end-of-input consumes the next expected sequence. Abort does not consume a
sequence and never claims provider hard cancellation.

Control A adds no `VoiceInputSession` or `RealtimeSession` streaming method.
The current runtime continues to report `audio_chunk_input_supported=False`.
Partial transcript delivery, live stream ownership, typed runtime rejection,
and backpressure remain later controls.

See `docs/v600_public_audio_chunk_streaming.md`.

```text
checkpoint: FW-RT6-12a Control A
baseline head: d5e707fa4bca34322b9a2319696273b129b6f395
exact implementation surface: 6 files
explicit public namespace: framework.voice_input_streaming
namespace exports: 9 / EXACT
stream sequence: ZERO_BASED / STRICT_NEXT_EXPECTED
end-of-input sequence: NEXT_EXPECTED
abort sequence consumption: NONE
raw audio in repr or public projection: False
root-public names: 127 / UNCHANGED
runtime/session adoption: DEFERRED
partial transcript event delivery: DEFERRED
backpressure: DEFERRED_TO_FW-RT6-12b
provider/network/audio-read/microphone/playback/real VTS execution: False
docs/v600_tasklist.md changed: False
FW-RT6-12a tasks: 0 / 7 CLOSED
Control B implementation: NOT_AUTHORIZED
aggregate acceptance: NOT_AUTHORIZED
commit / push: NOT_AUTHORIZED
```
<!-- FW-RT6-12a-A-PUBLIC-AUDIO-CHUNK:END -->


<!-- FW-RT6-12a-B-VOICE-INPUT-STREAMING:BEGIN -->
## FW-RT6-12a Control B — VoiceInputSession audio streaming adoption

`VoiceInputSession` now accepts an explicitly configured provider-neutral
streaming adapter. The additive public members are:

```text
streaming_capability
last_stream_result
configure_audio_streaming(adapter)
begin_audio_stream(config)
send_audio_chunk(chunk)
end_audio_input(marker)
abort_audio_stream(request)
```

The default remains unsupported and mock-safe. The deterministic fake adapter
in `framework.voice_input_streaming_adapter` enables offline partial/final
event verification without reading or decoding audio content. Ordered chunk,
format, size, duration, end, abort, duplicate-terminal, and post-close facts
remain typed. Partial events are canonical v6 events and are not projected into
the v5 mapping callback.

The Framework root remains 127 names and the existing voice-input factory
signature is unchanged. `RealtimeSession` gains no streaming method and its
capability remains false. Backpressure remains FW-RT6-12b.

```text
checkpoint: FW-RT6-12a Control B
baseline: f07105742ea6068a6d1655d737c160a5f3487dd5
exact change surface: 10 files
Control A: COMPLETED / VERIFIED / ACCEPTED / COMMITTED / PUSHED / CLOSED
Control B: IMPLEMENTED / AWAITING_REVIEW
VoiceInputSession adoption: True
explicit adapter namespace: framework.voice_input_streaming_adapter
adapter namespace exports: 2 / EXACT
partial/final correlation: SAME SESSION / TURN / GENERATION
partial legacy projection: False
raw audio public projection/event/result: False
provider hard-cancel claimed: False
root-public names: 127 / UNCHANGED
factory signatures: UNCHANGED
RealtimeSession adoption: False / UNCHANGED
backpressure: DEFERRED_TO_FW-RT6-12b
provider/network/audio-file/microphone/playback/real VTS execution: False
docs/v600_tasklist.md changed: False
FW-RT6-12a tasks: 0 / 7 CLOSED
Control B acceptance sync: NOT_AUTHORIZED
aggregate acceptance: NOT_AUTHORIZED
commit / push: NOT_AUTHORIZED
```
<!-- FW-RT6-12a-B-VOICE-INPUT-STREAMING:END -->


<!-- FW-RT6-12a-C-AUDIO-STREAMING-ACCEPTANCE:BEGIN -->
## FW-RT6-12a Control C — aggregate audio-chunk acceptance

The accepted v6 audio-chunk boundary has two explicit namespaces:

- `framework.voice_input_streaming` contains the exact nine immutable
  operation, capability, chunk, end, abort, and result contracts;
- `framework.voice_input_streaming_adapter` contains the exact two explicit
  adapter contracts used for provider-neutral integration and offline tests.

Neither namespace adds a Framework-root export. The root remains the frozen
127-name application inventory. The existing voice-input factory signature is
unchanged, `RealtimeSession` gains no audio-streaming member, and a default
`VoiceInputSession` reports streaming as unsupported.

An application that explicitly configures a supported adapter may begin one
stream, send non-empty zero-based chunks in exact order, observe typed retry or
terminal rejection, send the ordered next-sequence end marker, or request a
cooperative abort. Framework enforces the advertised encoding, per-chunk byte
limit, cumulative duration, stream identity, and sequence.

Partial and final transcripts use the existing canonical v6 event vocabulary.
Every event from one stream carries the same Framework-owned session, turn,
and generation identity and a strictly increasing event sequence. Streaming
transcripts do not expand the retained v5 mapping callbacks. The final typed
result is available from `VoiceInputSession.last_stream_result`.

Raw chunk bytes remain application-owned and are absent from representations,
public projections, events, and results. Abort does not prove provider hard
cancellation or physical termination of application-owned capture. Queue and
backpressure behavior are not part of FW-RT6-12a and remain FW-RT6-12b work.

```text
checkpoint: FW-RT6-12a Control C
baseline head: 1b829c092ddb4651c3d5cdea687bbffa645ee6c5
exact aggregate surface: 7 files
Control A: COMPLETED / VERIFIED / ACCEPTED / COMMITTED / PUSHED / CLOSED
Control B: COMPLETED / VERIFIED / ACCEPTED / COMMITTED / PUSHED / CLOSED
Control C: IMPLEMENTED / AWAITING_REVIEW
dedicated aggregate gate: check_v600_public_audio_chunk_streaming_acceptance.py
focused tests: 36 / PASS
full unit suite: 711 / PASS
contract namespace exports: 9 / EXACT / EXPLICIT_ONLY
adapter namespace exports: 2 / EXACT / EXPLICIT_ONLY
VoiceInputSession adoption: True / EXPLICIT_ADAPTER_ONLY
RealtimeSession adoption: False / UNCHANGED
default audio chunk support: False / TRUTHFUL
canonical partial/final correlation: PASS
legacy mapping callback expansion: False
provider hard-cancel claimed: False
host capture physical-stop claimed: False
raw audio public exposure: False
root-public names: 127 / UNCHANGED
factory signatures: UNCHANGED
backpressure: DEFERRED_TO_FW-RT6-12b
provider/network/audio-file/microphone/playback/real VTS execution: False
FW-RT6-12a tasks: 7 / 7 ACCEPTED-CANDIDATE
final acceptance sync: NOT_AUTHORIZED
FW-RT6-12b: NOT_AUTHORIZED
commit / push: NOT_AUTHORIZED
```

Control C adds aggregate documentation and verification only. It changes no
runtime source, provider implementation, application-integration contract,
streaming guide, root manifest, factory, version label, example, or README.
<!-- FW-RT6-12a-C-AUDIO-STREAMING-ACCEPTANCE:END -->


<!-- FW-RT6-12b-A-PUBLIC-BACKPRESSURE:BEGIN -->
## FW-RT6-12b Control A — explicit backpressure namespace

`framework.backpressure` is the stable, explicit-only v6.0 contract namespace
for flow-control capability, admission, observation, pause/resume results, and
non-silent overflow diagnostics. It exports exactly 12 names and adds nothing
to the frozen 127-name Framework root.

The contract has four exact boundaries: `audio_input`, `response_delta`,
`voice_output`, and `event_subscriber`. A supported capability declares fixed
maximum pending and in-flight counts, retryable rejection, and overflow-event
support. `reject_newest` is the only Control A overflow policy: the rejected
item is not consumed, `dropped` remains false, and the caller may retry after
capacity becomes available. Silent loss is never a valid result.

`pause` blocks new admission without cancelling or dropping accepted work;
`resume` reopens admission. Repeated pause/resume and closed-state operations
produce typed rejection codes. All public objects are immutable and expose
only opaque IDs, bounded counts, enums, safe messages, and public-safe
metadata. They do not expose raw audio, text deltas, voice payloads, subscriber
payloads, private paths, or provider exceptions.

```text
checkpoint: FW-RT6-12b Control A
baseline: 3153efd68213575e39802f0857d05aee693df255
exact change surface: 6 files
namespace: framework.backpressure
namespace exports: 12 / EXACT / EXPLICIT_ONLY
boundary count: 4 / EXACT
maximum pending/in-flight: CONTRACTED
pause/resume: CONTRACTED / NO_CANCEL_OR_DROP
retryable capacity rejection: CONTRACTED
overflow event: CONTRACTED / NON_SILENT
silent drop: PROHIBITED
root-public names: 127 / UNCHANGED
runtime queue adoption: False / CONTROL_B
provider/network/audio-device/playback execution: False
docs/v600_tasklist.md changed: False
FW-RT6-12b tasks: 0 / 6 CLOSED
Control A: IMPLEMENTED / AWAITING_REVIEW
Control A acceptance sync: NOT_AUTHORIZED
Control B / aggregate acceptance / commit / push: NOT_AUTHORIZED
```
<!-- FW-RT6-12b-A-PUBLIC-BACKPRESSURE:END -->


<!-- FW-RT6-12b-B-PUBLIC-BACKPRESSURE:BEGIN -->
## FW-RT6-12b Control B — bounded runtime adoption

The internal explicit-only `framework.backpressure_runtime` module now owns a
thread-safe `BoundedBackpressureRuntime`. It retains opaque item identities and
bounded counts only; payload ownership stays with the adopting runtime. It is
not re-exported from the Framework root and the root inventory remains exactly
127 names.

All four accepted boundaries now have one concrete owner:

| Boundary | Concrete owner | Pending / in-flight limit |
| --- | --- | --- |
| `audio_input` | `VoiceInputStreamRuntime`, observed by `VoiceInputSession` | 1 / 1 |
| `response_delta` | `RealtimeEventHub`, observed by `RealtimeSession` | 64 / 1 |
| `event_subscriber` | `RealtimeEventHub`, observed by `RealtimeSession` | 64 / 1 |
| `voice_output` | `BoundedVoiceSynthesisPendingQueue` | configured depth / 1 |

The event hub admits delivery before committing sequence/history state. A
capacity or pause rejection therefore consumes no event sequence and causes no
delivery. Reentrant accepted events remain serialized; `reject_newest`
preserves the already accepted FIFO. Audio-input admission occurs before its
provider-neutral adapter call so a concurrent chunk is rejected without
waiting. The voice-output queue maps its established result vocabulary to the
generic `BackpressureAdmissionResult` without placing synthesis request text in
public state.

Pause/resume blocks or reopens new admission only. It never cancels or drops
pending or in-flight work. Close rejects new work terminally while existing
accepted ownership remains explicit until completion or caller-requested clear.

```text
checkpoint: FW-RT6-12b Control B
baseline: fa12002e898a88bc9d9025004b0e4b26772d8187
exact change surface: 11 files
runtime namespace: framework.backpressure_runtime / EXPLICIT_ONLY
runtime namespace exports: 1 / EXACT
stable contract namespace: framework.backpressure / 12 / UNCHANGED
boundary count: 4 / ADOPTED
overflow policy: reject_newest
typed retryable capacity rejection: PASS
pause/resume accepted-work cancellation: False
silent drop: PROHIBITED
root-public names: 127 / UNCHANGED
factory signatures and API version labels: UNCHANGED
provider/network/audio-device/playback execution: False
docs/v600_tasklist.md changed: False
FW-RT6-12b tasks: 0 / 6 CLOSED
Control A: COMPLETED / VERIFIED / ACCEPTED / COMMITTED / PUSHED / CLOSED
Control B: IMPLEMENTED / AWAITING_REVIEW
Control B acceptance sync / aggregate / commit / push: NOT_AUTHORIZED
```
<!-- FW-RT6-12b-B-PUBLIC-BACKPRESSURE:END -->


<!-- FW-RT6-12b-C-BACKPRESSURE-ACCEPTANCE:BEGIN -->
## FW-RT6-12b Control C — aggregate backpressure acceptance

The accepted v6 backpressure boundary consists of two explicit-only
namespaces. `framework.backpressure` contains the exact 12 immutable contract
types, while `framework.backpressure_runtime` contains the single bounded
runtime owner. Neither namespace enlarges the frozen 127-name Framework root.

All four contracted boundaries have concrete runtime ownership:

- `audio_input`: `VoiceInputStreamRuntime`, observed by `VoiceInputSession`;
- `response_delta`: `RealtimeEventHub`, observed by `RealtimeSession`;
- `voice_output`: `BoundedVoiceSynthesisPendingQueue`;
- `event_subscriber`: `RealtimeEventHub`, observed by `RealtimeSession`.

Each owner declares fixed pending and in-flight capacity. `reject_newest`
returns caller-owned work through a typed retryable rejection when capacity is
full or admission is paused. Closure is terminal. Capacity rejection emits a
public-safe overflow event and never silently consumes or drops the rejected
payload.

Pause and resume affect new admission only. Accepted pending and in-flight work
remains owned until explicit completion or caller-requested withdrawal. Public
capabilities, snapshots, results, and overflow events expose opaque IDs and
bounded counts only; raw audio, response text, synthesis requests, subscriber
events, provider objects, and private paths remain outside the projection.

```text
checkpoint: FW-RT6-12b Control C
baseline head: 51e7ff75b2f17cecb1c21ac696d0c254aa033863
exact aggregate surface: 7 files
Control A: COMPLETED / VERIFIED / ACCEPTED / COMMITTED / PUSHED / CLOSED
Control B: COMPLETED / VERIFIED / ACCEPTED / COMMITTED / PUSHED / CLOSED
Control C: IMPLEMENTED / AWAITING_REVIEW
dedicated aggregate gate: check_v600_backpressure_acceptance.py
focused tests: 42 / PASS
full unit suite: 753 / PASS
contract namespace exports: 12 / EXACT / EXPLICIT_ONLY
runtime namespace exports: 1 / EXACT / EXPLICIT_ONLY
runtime boundaries: 4 / 4 ADOPTED
maximum pending/in-flight: FIXED PER OWNER
overflow policy: reject_newest / NON_SILENT
capacity and pause rejection: TYPED / RETRYABLE / NON_CONSUMING
closed rejection: TYPED / TERMINAL
pause/resume accepted-work cancellation: False
silent drop: PROHIBITED
raw payload public exposure: False
root-public names: 127 / UNCHANGED
factory signatures and API/schema labels: UNCHANGED
provider/network/audio-device/playback/real VTS execution: False
FW-RT6-12b tasks: 6 / 6 ACCEPTED-CANDIDATE
final acceptance sync: NOT_AUTHORIZED
FW-RT6-12c: NOT_AUTHORIZED
commit / push: NOT_AUTHORIZED
```

Control C adds aggregate documentation and verification only. It changes no
Framework runtime source, provider implementation, application-integration
contract, backpressure guide, root manifest, factory, version label, example,
or README.
<!-- FW-RT6-12b-C-BACKPRESSURE-ACCEPTANCE:END -->


<!-- FW-RT6-12c-A-PUBLIC-NATURAL-TURN:BEGIN -->
## FW-RT6-12c Control A — experimental natural-turn capability boundary

The explicit-only `framework.natural_turn` namespace defines six public names
and an exact seven-extension inventory. It is not imported by the Framework
root, so the frozen root remains exactly 127 names. Importing the namespace or
creating its immutable models activates no session, adapter, device, provider,
network, playback, background task, or real VTS work.

The seven extensions are independent: microphone listening while speaking,
VAD-based automatic detection, wake word, background input monitoring,
automatic next-turn capture, echo cancellation, and noise suppression. There
is no combined natural-turn mode, and one supported extension never implies
support for any other extension.

Every default capability is experimental, explicitly activated, unsupported,
host-owned, and execution-free. A future supported capability must name an
explicit adapter owner and still requires a separately authorized exact
contract and runtime-adoption control.

```text
checkpoint: FW-RT6-12c Control A
baseline: e5a41949370d341448e51ba47a6209b14dee9f80
exact change surface: 6 files
namespace: framework.natural_turn
namespace exports: 6 / EXACT / EXPLICIT_ONLY
extension count: 7 / EXACT / INDEPENDENT
combined natural-turn mode: NONE
default support: 0 / 7
default owner: host_application
explicit activation required: True
microphone/background/provider/network execution by default: False
runtime/session adoption: False / CONTROL_B NOT_AUTHORIZED
root-public names: 127 / UNCHANGED
provider/network/audio-device/playback/background/real VTS execution: False
docs/v600_tasklist.md changed: False
v6.0.0 P0 acceptance requirement: False
Control A: IMPLEMENTED / AWAITING_REVIEW
Control A acceptance sync: NOT_AUTHORIZED
Control B / aggregate acceptance / commit / push: NOT_AUTHORIZED
```
<!-- FW-RT6-12c-A-PUBLIC-NATURAL-TURN:END -->


<!-- FW-RT6-12c-B-PUBLIC-SESSION-CAPABILITIES:BEGIN -->
## FW-RT6-12c Control B — RealtimeSession capability snapshot

`RealtimeSession` gains one additive read-only property:

```python
session.natural_turn_capabilities
```

It returns a session-owned immutable `NaturalTurnCapabilitySet` containing the
exact seven independent Control A entries. The same snapshot object remains
readable after close. All entries remain unsupported, experimental,
host-owned, execution-free, and explicitly activated.

The property uses a lazy import so `import framework`, ordinary realtime
session construction, close, and the existing `capabilities` property do not
load the explicit-only `framework.natural_turn` namespace. Reading the new
property loads only the provider-neutral data contract.

Control B adds no natural-turn adapter, configuration method, activation
method, automatic session transition, microphone access, VAD execution,
background listener, provider/network call, playback, or signal-processing
implementation. `VoiceInputSession`, `RealtimeSessionConfig`, factory
signatures, event/result/error shapes, API/schema versions, the root manifest,
and the frozen 127-name Framework root remain unchanged.

```text
checkpoint: FW-RT6-12c Control B
baseline: b556712bb20465cf712be449b7c956f784b22044
exact change surface: 8 files
session property: natural_turn_capabilities / READ_ONLY
extensions: 7 / EXACT / INDEPENDENT
default supported: 0 / 7
combined natural-turn mode: NONE
adapter/configuration/activation API: NONE
VoiceInputSession adoption: False
root-public names: 127 / UNCHANGED
provider/network/audio-device/playback/background/real VTS execution: False
FW-RT6-12c roadmap items closed: 0 / 7
Control B: IMPLEMENTED / AWAITING_REVIEW
Control B acceptance sync / aggregate / commit / push: NOT_AUTHORIZED
```
<!-- FW-RT6-12c-B-PUBLIC-SESSION-CAPABILITIES:END -->


<!-- FW-RT6-12c-C-NATURAL-TURN-ACCEPTANCE:BEGIN -->
## FW-RT6-12c Control C — natural-turn aggregate acceptance

Control C aggregates the two accepted natural-turn contracts without adding
runtime behavior. The explicit-only `framework.natural_turn` vocabulary remains
exactly six exports and seven independent extensions. `RealtimeSession` remains
the only session owner, through one cached, immutable, read-only
`natural_turn_capabilities` snapshot whose default support is still 0 / 7.

The aggregate does not combine the extensions into a mode and does not add an
adapter, configuration, activation, start, stop, observation, or automatic-turn
API. `VoiceInputSession`, factory signatures, event/result/error shapes,
API/schema versions, and the frozen 127-name Framework root remain unchanged.
No provider, network, audio-device, playback, background, or real VTS execution
is introduced.

```text
checkpoint: FW-RT6-12c Control C
baseline head: f92d7dcf20e5a5591a406329fd1d0fb96b186b64
Control A implementation and acceptance: b556712bb20465cf712be449b7c956f784b22044
Control B implementation and acceptance: f92d7dcf20e5a5591a406329fd1d0fb96b186b64
exact Control C surface: 7 files
Control A: COMPLETED / VERIFIED / ACCEPTED / COMMITTED / PUSHED / REMOTELY_VERIFIED / CLOSED
Control B: COMPLETED / VERIFIED / ACCEPTED / COMMITTED / PUSHED / REMOTELY_VERIFIED / CLOSED
Control C: IMPLEMENTED / AWAITING_REVIEW
accepted aggregate contracts: 2 / 2
namespace exports: 6 / EXACT / EXPLICIT_ONLY
natural-turn extensions: 7 / EXACT / INDEPENDENT
session adoption: RealtimeSession / READ_ONLY_CAPABILITY_SNAPSHOT
default supported extensions: 0 / 7
combined natural-turn mode: NONE
adapter/configuration/activation/execution API: NONE
VoiceInputSession adoption: False
root-public names: 127 / UNCHANGED
provider/network/audio-device/playback/background/real VTS execution: False
FW-RT6-12c roadmap items closed: 0 / 7 / UNCHANGED
final acceptance sync: NOT_AUTHORIZED
FW-RT6-13a: NOT_AUTHORIZED
commit / push: NOT_AUTHORIZED
```

This aggregate changes documentation and verification only. It does not change
Framework runtime source, the application-integration contract, the natural-turn
guide, root API manifest, provider namespace, example, README, or any of the
seven separately gated future roadmap items.
<!-- FW-RT6-12c-C-NATURAL-TURN-ACCEPTANCE:END -->


<!-- FW-RT6-13a-INTEGRATED-FAKE-RUNTIME:BEGIN -->
## FW-RT6-13a — integrated fake-runtime final acceptance sync

Applications receive no new facade member in this checkpoint. The dedicated
provider-free suite composes the existing public session lifecycle with the
explicit-only deterministic fake runtime and verifies text-only normal turn,
host audio -> transcript -> text -> TTS -> motion, user stop during response
stream, user speech interrupt during voice output, duplicate interrupt, late
response delta, late TTS artifact, late motion completion, queue overflow,
session reset, session close during active turn, post-close operation rejection,
and exact event trace / terminal result behavior.

All fake adapters are local test doubles. No provider SDK, network, microphone,
audio playback, real VTS runtime, private credential, or raw audio is used.
`RealtimeSession`, root exports, factory signatures, and production event/result
models remain unchanged.

```text
checkpoint: FW-RT6-13a
baseline head: 888e17685f71688f038bbed1a113c4b317b057dd
implementation commit: 0e61ca4154a48f5b41999be40129579d44e21cde
acceptance-sync baseline: 0e61ca4154a48f5b41999be40129579d44e21cde
implementation: COMPLETED / VERIFIED / ACCEPTED / COMMITTED / PUSHED / REMOTELY_VERIFIED / CLOSED
acceptance sync: IMPLEMENTED / AWAITING_REVIEW
implementation surface: docs/tests/acceptance script only
acceptance-sync surface: 5 files / CONTRACT_AND_GATE_STATE_ONLY
fake-only integrated suite: PASS
exactly-once terminal: PASS
stale rejection: PASS
network/provider/microphone/playback: False
RealtimeSession production orchestration changed: False
root-public names: 127 / UNCHANGED
FW-RT6-13a tasklist state: 13 / 13 ACCEPTED
FW-RT6-13b exact contract review: AUTHORIZED_AFTER_SYNC_COMMIT_PUSH
FW-RT6-13b implementation: NOT_AUTHORIZED
acceptance-sync commit / push: NOT_AUTHORIZED
```
<!-- FW-RT6-13a-INTEGRATED-FAKE-RUNTIME:END -->


<!-- FW-RT6-13b-GUARDED-REAL-RUNTIME:BEGIN -->
## FW-RT6-13b — explicit guarded real-runtime final acceptance sync

`framework.guarded_real_runtime` is an explicit-only provider-neutral package.
It adds no `framework` root export, changes no facade/session factory signature,
and imports no provider SDK. Its configuration hides the four host-owned stage
factories from representation and requires two independent booleans before any
factory or stage preflight can be reached.

The public-safe composition result distinguishes disabled, provider-execution
blocked, incomplete, preflight-failed, and ready states. It always contains one
ordered result for voice input, text generation, voice output, and motion. Each
stage result exposes only fixed status/safe text, retryability, and reach
booleans. Raw exceptions and provider/private objects are never retained.

On complete preflight success, the hidden `session_config` contains the existing
four provider-neutral stage protocols with `real_runtime_enabled=True`. This is
an ownership/configuration handoff only. Provider execution still occurs solely
inside the host-supplied stages; composition itself does not claim a network,
microphone, playback, or VTS side effect.

```text
checkpoint: FW-RT6-13b
baseline head: 1a1e9ab676caa606ba6bd2741f8c3b9ca1700e0c
status: COMPLETED / VERIFIED / ACCEPTED / AWAITING_COMMIT_PUSH
exact surface: 7 files
acceptance-sync surface: 5 files / CONTRACT_AND_GATE_STATE_ONLY
root-public names: 127 / UNCHANGED
provider SDK import before double opt-in: False
private configuration/evidence exposure: False
stage reach results: 4 / EXACT
dedicated tests: 10 / PASS
related tests: 122 / PASS
full Framework unit suite: 801 / PASS
tasklist state: 10 / 10 ACCEPTED
FW-RT6-13c exact contract review: AUTHORIZED_AFTER_SYNC_COMMIT_PUSH
FW-RT6-13c implementation: NOT_AUTHORIZED
acceptance-sync commit / push: NOT_AUTHORIZED
```
<!-- FW-RT6-13b-GUARDED-REAL-RUNTIME:END -->


<!-- FW-RT6-13c-REAL-RUNTIME-OPERATOR:BEGIN -->
## FW-RT6-13c — no facade adoption; final operator acceptance sync

FW-RT6-13c adds scripts, tests, and documentation only. It adds no root-public
symbol, changes no factory signature, and does not make real
`RealtimeSession.run_turn()` executable. The root-public manifest remains
exactly 127 names.

The operator runner lazily reached existing accepted boundaries: root-public
real STT and motion, the explicitly imported injected-client streaming LLM
adapter, and the provider-neutral voice-artifact control. Host playback remains
outside Framework. The runner may record only fixed booleans/counts and never
publicly expose private text, paths, provider/model/voice/hotkey/selector data,
payloads, audio, or exception details.

The separately authorized run completed all nine scenarios, and the independent
exact-allowlist verifier accepted its private evidence. This sync records only
those public-safe markers; it does not import the evidence file or run ID.

```text
checkpoint: FW-RT6-13c / FINAL_ACCEPTANCE_SYNC
baseline head: cf660a0c4eb4373f21dfdd779a5f98b64457d791
implementation commit: 8a4c4cabfd1360bb9645c0ffb07efa856ec9322b
acceptance-sync baseline: 8a4c4cabfd1360bb9645c0ffb07efa856ec9322b
status: COMPLETED / REAL_EXECUTED / VERIFIED / ACCEPTED / AWAITING_COMMIT_PUSH
exact acceptance-sync surface: 6 files
root-public names: 127 / UNCHANGED
new root exports: 0
factory signature changes: 0
production Framework source changes: 0
provider imports during framework/operator-tool import: 0
provider execution in provider-free tests: False
dedicated provider-free tests: 15 / PASS
related stage/session/provider-neutral tests: 200 / PASS
full Framework unit suite: 816 / PASS
canonical scenarios closed: 9 / 9 ACCEPTED
real operator execution: COMPLETED / OPERATOR_CONFIRMED
private evidence validation: ACCEPTED_BY_INDEPENDENT_VALIDATOR
private evidence imported/read by acceptance sync: False
provider hard cancel claimed: False
physical playback stop claimed by Framework: False
private values or paths exposed: False
raw audio/payload/exception/text exposed: False
private model/hotkey/selector exposed: False
repository clean after real operator run: True
RealtimeSession real orchestration changed/enabled: False
FW-RT6-13c tasks: 9 / 9 ACCEPTED
FW-RT6-14a exact contract review: AUTHORIZED_AFTER_SYNC_COMMIT_PUSH
FW-RT6-14a implementation: NOT_AUTHORIZED
commit / push: NOT_AUTHORIZED
```
<!-- FW-RT6-13c-REAL-RUNTIME-OPERATOR:END -->


<!-- FW-RT6-14a-AGGREGATE-CONFORMANCE:BEGIN -->
## FW-RT6-14a — public facade aggregate conformance

FW-RT6-14a adds documentation, a provider-free checker, and twelve dedicated
tests only. It adds no root export, facade member, factory parameter, result or
event field, error code, API/schema version, provider namespace, runtime stage,
or execution claim.

The frozen `framework.__all__` surface remains 127 names and the machine
manifest is byte-for-byte unchanged. Default `RealtimeSession` capability
claims remain mock/unsupported as applicable; natural-turn capability claims
remain seven independent experimental default-off entries. Compatibility
profiles remain explicit-only, lazy, silent, and execution-free.

```text
checkpoint: FW-RT6-14a / FINAL_ACCEPTANCE_SYNC
baseline head: 8f0be2cdcdf92d039c2d957f6d1eaf90e7388298
implementation commit: c4b0bc7e00d08d9e89e6336b9545c3b2cb375741
acceptance-sync baseline: c4b0bc7e00d08d9e89e6336b9545c3b2cb375741
implementation: COMPLETED / VERIFIED / COMMITTED / PUSHED / REMOTELY_VERIFIED
acceptance sync: IMPLEMENTED / VERIFIED / ACCEPTED / AWAITING_COMMIT_PUSH
exact implementation surface: 6 files
exact acceptance-sync surface: 5 files
production Framework source changes: 0 files
new root-public names: 0
root-public names: 127 / UNCHANGED
root-public manifest changed: False
dedicated aggregate tests: 12 / PASS
full Framework unit suite: 828 / PASS
current-compatible smoke dependencies: 11 / PASS
tracked smoke_v600 files: 93 / CLASSIFIED
historical smoke_v600 files: 91 / SOURCE_EVIDENCE_ONLY
provider/network/microphone/playback/VTS execution: False
private configuration/evidence read or written: False
FW-RT6-14a canonical tasks: 12 / 12 ACCEPTED
FW-RT6-14a final acceptance sync: PASS
FW-RT6-14b exact contract review: AUTHORIZED_AFTER_SYNC_COMMIT_PUSH
FW-RT6-14b implementation: NOT_AUTHORIZED
commit / push: NOT_AUTHORIZED
```

The aggregate gate is a verification boundary, not a new facade. Historical
smoke programs remain append-only evidence of the HEAD/checklist/test-count
state they accepted and are not relabeled as current executable contracts.
After this exact five-file sync is committed, pushed, and remotely verified,
only FW-RT6-14b exact contract review is authorized.
<!-- FW-RT6-14a-AGGREGATE-CONFORMANCE:END -->


<!-- FW-RT6-14b-DOCUMENTATION-FREEZE:BEGIN -->
## FW-RT6-14b — public facade documentation freeze candidate

FW-RT6-14b changes documentation and its provider-free checker only. It adds no
root-public name, factory parameter, facade member, result/event/error field,
API/schema version, provider namespace, runtime stage, or execution behavior. The
frozen root-public surface remains exactly 127 names.

The public facade is capability-first:

- v5 standalone sessions remain supported;
- default `RealtimeSession` remains the provider-free `v5_skeleton` profile;
- `real_runtime_enabled=True` explicitly requests `v6_unified`;
- incomplete configuration and failed preflight produce typed public
  unavailability and never silently execute the mock path as real work;
- session/turn/generation identity, monotonic event ordering, exactly-once
  terminality, and stale-result rejection remain Framework contract boundaries;
- microphone capture and physical playback remain host-owned;
- cooperative cancellation is not a provider hard-cancel claim;
- a host playback-stop request/acknowledgement is not a claim that Framework
  physically stopped a media engine or speaker.

The current integration set is:

- `README.md` — current v6 source status plus a clearly delimited append-only
  historical development log;
- `docs/advanced_runtime.md` — frozen lifecycle, interruption, TTS-work, playback,
  recovery, security, and experimental-scope behavior;
- `docs/app_integration_contract.md` — host ownership and integration rules;
- `docs/public_facade.md` — compatibility and public-facade truth;
- `docs/v600_v5_to_v6_session_migration.md` — phased capability-first migration;
- `docs/v600_capability_event_error_reference.md` — exact capability, 48-event,
  error, outcome, and recovery vocabulary;
- `docs/v600_tasklist.md` — append-only implementation/acceptance state;
- `scripts/check_v600_documentation_freeze.py` — provider-free exact-surface and
  documentation gate.

```text
checkpoint: FW-RT6-14b / IMPLEMENTATION_CANDIDATE
baseline head: 7d65771784ddc5409076909f874d098758486d98
baseline subject: docs: close FW-RT6-14a
status: IMPLEMENTED / VERIFIED / AWAITING_REVIEW
exact implementation surface: 8 files
production Framework source changes: 0 files
test source changes: 0 files
root-public names: 127 / UNCHANGED
v6 source version: 6.0.0.dev0
v6.0.0 publication status: DOCUMENTATION_FROZEN / NOT_RELEASED
latest published release: v5.5.0
dedicated aggregate tests: 12 / PASS
full Framework unit suite: 828 / PASS
current-compatible smoke dependencies: 11 / PASS
provider/network/microphone/playback/VTS execution: False
private configuration/evidence read or written: False
RealtimeSession real orchestration changed/enabled: False
FW-RT6-14b canonical tasks: 0 / 8 CLOSED / UNCHANGED
FW-RT6-14b final acceptance sync: NOT_AUTHORIZED
FW-RT6-14c implementation: NOT_AUTHORIZED
commit / push: NOT_AUTHORIZED
```

The v6.0.0 source documentation freeze is not a package, tag, GitHub Release, or
publication. The accepted FW-RT6-13c operator remains dedicated acceptance tooling
and does not become a new facade execution claim. Natural-turn controls remain
experimental and independently capability-gated.
<!-- FW-RT6-14b-DOCUMENTATION-FREEZE:END -->


<!-- FW-RT6-14b-FINAL-ACCEPTANCE-SYNC:BEGIN -->
## FW-RT6-14b — public facade final acceptance sync

The documentation freeze adds no facade surface. The implementation commit and
this acceptance sync preserve the exact 127-name root-public manifest, public
factory signatures, result/event/error shapes, compatibility profiles, and
execution truthfulness.

```text
checkpoint: FW-RT6-14b final acceptance sync
acceptance-sync baseline head: 72cfa09f6551e1fc3d042777733627c900237cdc
implementation commit: 72cfa09f6551e1fc3d042777733627c900237cdc
implementation: COMPLETED / VERIFIED / COMMITTED / PUSHED / REMOTELY_VERIFIED
final acceptance-sync exact surface: 8 files
production Framework source changes: 0 files
test source changes: 0 files
new root-public names: 0
root-public names: 127 / UNCHANGED
root-public manifest changed: False
API/schema version changes: 0
provider hard cancel claimed: False
Framework physical playback stop claimed: False
RealtimeSession real orchestration changed/enabled: False
provider/network/microphone/playback/VTS execution: False
private configuration/evidence read or written: False
FW-RT6-14b tasks: 8 / 8 ACCEPTED
FW-RT6-14b final acceptance sync: PASS
FW-RT6-14b: COMPLETED / VERIFIED / ACCEPTED / CLOSED_AFTER_SYNC_COMMIT_PUSH
FW-RT6-14c exact contract review: AUTHORIZED_AFTER_SYNC_COMMIT_PUSH
FW-RT6-14c implementation: NOT_AUTHORIZED
acceptance-sync commit / push: NOT_AUTHORIZED
```

This sync records reviewed public-safe facts only. It does not publish v6.0.0
or authorize FW-RT6-14c implementation.
<!-- FW-RT6-14b-FINAL-ACCEPTANCE-SYNC:END -->

<!-- FW-RT6-14c-DETERMINISTIC-RELEASE:BEGIN -->
## FW-RT6-14c release metadata and public facade

`framework.__version__` is now `6.0.0`; the 127-name root-public manifest and
all API/schema constants remain unchanged. `LATEST_PUBLISHED_RELEASE` remains
`5.5.0` until public release verification completes.

The deterministic package gate verifies exact committed membership, duplicate
and private artifact rejection, byte-identical rebuild, SHA-256 integrity, and
an isolated package import. It creates no public API and executes no provider,
network, microphone, playback, or VTS path.

```text
tag / push / GitHub Release: NOT_AUTHORIZED
official ZIP + SHA-256 sidecar: NOT_AUTHORIZED / NOT_WRITTEN
```
<!-- FW-RT6-14c-DETERMINISTIC-RELEASE:END -->

<!-- FW-RT6-14c-RELEASE-STATUS-SYNC:BEGIN -->
## FW-RT6-14c release-status acceptance sync

The committed implementation at
`9ffa623d21e6096213c9beb504f4c06150aeba8f` is remotely verified. The first
seven deterministic package controls are accepted; no public facade name,
signature, event/result/error shape, API/schema constant, or runtime behavior
changes in this sync.

```text
framework.__version__: 6.0.0
latest published release: 5.5.0 / UNCHANGED
release-status sync commit: 6d83dac01ff406b258e611447ade4c03191b7c95 / REMOTELY_VERIFIED
root-public names: 127 / UNCHANGED
FW-RT6-14c canonical tasks: 7 / 14 ACCEPTED
pre-tag readiness: READY_FOR_OFFICIAL_PACKAGE_BUILD_AND_STRICT_CHECK
strict tag readiness: NOT_RUN
official ZIP + SHA-256 sidecar: NOT_WRITTEN
annotated tag / push / GitHub Release: NOT_AUTHORIZED / NOT_RUN
```
<!-- FW-RT6-14c-RELEASE-STATUS-SYNC:END -->

<!-- FW-RT6-14c-PRE-TAG-READINESS:BEGIN -->
## FW-RT6-14c pre-tag public-surface checkpoint

The release-status sync commit is pushed and remotely verified. The pre-tag
checkpoint changes no root-public name, signature, result/event/error shape,
API/schema constant, compatibility profile, or runtime execution behavior.

```text
pre-tag baseline: 6d83dac01ff406b258e611447ade4c03191b7c95
pre-tag exact surface: 7 files
framework.__version__: 6.0.0
latest published release: 5.5.0 / UNCHANGED
root-public names: 127 / UNCHANGED
official package build + strict readiness: READY_FOR_SEPARATE_EXECUTION
annotated tag / push / GitHub Release: NOT_AUTHORIZED / NOT_RUN
```
<!-- FW-RT6-14c-PRE-TAG-READINESS:END -->

<!-- FW-RT6-14c-FINAL-ACCEPTANCE-SYNC:BEGIN -->
## FW-RT6-14c final published-release facade acceptance

`framework.__version__` and `LATEST_PUBLISHED_RELEASE` are now both `6.0.0`.
Publication adds no root-public name and changes no facade signature,
event/result/error shape, API/schema version, compatibility profile, or runtime
execution behavior.

```text
latest published release: 6.0.0
release commit: 61e15f62d1ecc5faee016abae82200f8de56c5dd
release tag: v6.0.0 / PUSHED / VERIFIED
GitHub Release: PUBLIC / VERIFIED
official assets: 2 / VERIFIED
official ZIP SHA-256: 6b303dba53830dc9bd65ec881bac6f498dbf80f0d0adf1385cea728a86e066f2
published asset redownload: VERIFIED
FW-RT6-14c canonical tasks: 14 / 14 ACCEPTED
root-public names: 127 / UNCHANGED
API/schema version changes: 0
runtime behavior changes: 0
final acceptance sync: AWAITING_SYNC_COMMIT_PUSH
```
<!-- FW-RT6-14c-FINAL-ACCEPTANCE-SYNC:END -->
