# App Integration Contract

This document describes the intended boundary between external application code and AI Character Framework.

The goal is to let apps use the framework as a library without depending on internal runtime details.

## Recommended import boundary

Application code should import from `framework`:

```python
from framework import FacadeError, create_text_chat_session
```

For voice output integrations, application code should also import only the public FW boundary:

```python
from framework import VoiceOutputRequest, create_voice_output_session
```

Avoid importing directly from internal packages such as `core`, `runtime`, `llm`, `tts`, `stt`, or `live2d` for app-facing integrations.

## Text chat compatibility in the development source

These notes apply to the v6.2.0 candidate. The source
reports 6.2.0 and Text Chat API 4.2. The published v6.1.1 release has its
own contract. The historical records below describe their original baselines.
See the [public facade](public_facade.md#current-text-chat-contract) for the
complete settings, result and error rules.

Keep the original positional order of `preset`, `character_name`, `provider`
and `model`. Pass `project_root` by keyword for preset and character resources.
The optional keyword arguments `max_output_tokens` and `response_mode` default
to `None` and `character`. Public raw is DISABLED and the factory rejects
it before generation.

Omitting the provider selects Gemini with Grok fallback, even if a model
name is supplied. A direct OpenAI call with no model selects gpt-6-luna.
An app that supplies gpt-4o-mini itself continues to request that model.
Updating FW alone cannot change an app's explicit choice. The default
1,000-token limit remains available without an explicit setting. Explicit
limits require support across all candidates.

New text compatibility profiles report 4.2. When restoring a saved 4.0 or 4.1 text
profile from its dictionary, keep its original contract_version. Other text
versions are rejected. The other session kinds retain their own versions.

For structured output, use the [public factory example](public_facade.md#structured-output).
Pass structured_output with name and schema, explicitly select openai and
gpt-6-luna, and call ask_result only. The factory rejects other routes, raw
mode and unsupported schemas before sending. The FW sends one strict request
with SDK retries disabled. No fallback or regeneration occurs. A saved profile
does not enable structured output.

Read the original text only on is_completed. In this mode the FW requires one
stop, normal stream completion and release, no refusal or tool call, and
valid JSON matching the schema. A usage-only final chunk can supply counters
but cannot supply a stop. Missing usage stays None. Failed, blocked, rejected,
interrupted and cancelled outcomes expose no partial text.

A turn commits both history entries together only after successful validation.
Concurrent requests on the same session are rejected. Reset clears history
and retains the schema. Close invalidates the session. Interrupt, reset or
close before send authorization prevents the SDK call. After authorization
the call occurs once and cancellation suppresses late results. An accepted
interrupt does not guarantee immediate transport cancellation.

Structured turns emit start and terminal notifications without the prompt,
schema or response body. No response delta or legacy chunk is delivered.
Completion events follow commitment. Cancelled turns emit an interruption
before reset or close notifications. Use the result for the text, and exclude
private inputs, responses and credentials from application logs.

The 18 fields of `TextChatSessionInfo` remain stable. Keep using `ask` for
text and `ask_stream` for chunks. Use `ask_result` for a `TextChatResult` and
check `is_completed` before using its text. Character replies can complete
with a length or unknown finish reason. Check the outcome separately.

The six original fields are `outcome`, `text`, `public_error_code`,
`safe_message`, `retryable` and `public_metadata`. If a consumer expects
exactly six keys, extract those keys explicitly. Both `fields` and `asdict`
now include eight entries. For mixed versions, use
`getattr(result, "finish_reason", "unknown")` and
`getattr(result, "usage", None)`. Treat missing usage and missing counters
as unknown. The added fields are keyword-only and leave the existing
comparison, repr and hashing rules intact.

Invalid settings raise `FacadeConfigError`. Unsupported settings raise
`FacadeProviderError`. Legacy character construction without an explicit
limit still maps ValueError to FacadeProviderError and propagates other
construction exceptions. Standard engines classify failures using safe
diagnostics. External LLMs retain exception identity for character `ask`
and `ask_stream`. A retryable result does not authorize automatic retry.
Existing event and interrupt behavior remains in effect.

## Session creation

v4.0.0 keeps `create_text_chat_session()` as the stable public constructor for external app integration.

```python
session = create_text_chat_session()
```

For direct provider mode:

```python
session = create_text_chat_session(
    provider="openai",
    model="gpt-6-luna",
)
```

If `provider` is omitted, the facade uses the default chat route with fallback.
If `provider` is provided, the facade uses direct provider mode.

A broader constructor such as `create_character_session()` is intentionally not introduced in v4.0.0.

Reason:

- v4.0.0 focuses on the text app integration SDK boundary.
- Voice, Live2D, realtime interruption, and always-on microphone behavior are not part of the v4.0.0 public session contract.
- A generic character session constructor could imply broader runtime support than this version guarantees.
- Future versions can add a broader constructor after the text session contract is stable.

## Public session metadata

Use `session.info` to inspect app-safe metadata:

```python
info = session.info

print(info.api_version)
print(info.session_type)
print(info.preset)
print(info.character_name)
print(info.llm_mode)
print(info.provider)
print(info.model)
print(info.output_language_code)
```

`session.info` is a `TextChatSessionInfo` instance.
It intentionally does not expose `RuntimeConfig`.

Apps may rely on these fields as the public text facade metadata contract:

- `preset`
- `character_name`
- `input_language_code`
- `output_language_code`
- `llm_mode`
- `provider`
- `model`
- `route_name`
- `api_version`
- `session_type`
- `supports_streaming`
- `supports_reset`
- `supports_interrupt`
- `supports_events`
- `supports_close`
- `supports_voice_input`
- `supports_voice_output`
- `supports_live2d`

In default route mode:

```python
info.llm_mode == "default_route"
info.provider is None
info.model is None
info.route_name == "chat"
```

In direct provider mode:

```python
info.llm_mode == "direct_provider"
info.provider == "openai"
info.model == "gpt-6-luna"
info.route_name is None
```

## Stable text session contract

External apps may rely on the following text session operations:

```python
session.ask(text)
session.ask_stream(text)
session.ask_result(text)
session.reset()
session.interrupt()
session.on_event(callback)
session.on_state_change(callback)
```

These methods are part of the stable app-facing contract for text sessions.

### `ask(text)`

Sends one user message and returns one complete assistant response.

Expected app-facing behavior:

- accepts a non-empty text string
- returns a response string
- preserves conversation state within the session
- raises a `FacadeError` subclass for framework-level integration errors

### `ask_stream(text)`

Sends one user message and yields response chunks.

Expected app-facing behavior:

- accepts a non-empty text string
- yields text chunks
- preserves conversation state within the session
- may stop yielding future chunks after `interrupt()` is requested
- raises a `FacadeError` subclass for framework-level integration errors

### `reset()`

Clears the app-facing conversation state for the current session.

Expected app-facing behavior:

- keeps the session object usable
- clears previous conversation history/state where supported by the provider
- does not require the app to recreate the session
- does not expose internal runtime objects

Stateless providers may treat reset as a no-op.

### `interrupt()`

Requests interruption of the current app-facing text session operation.

In v4.0.0, this is a limited public boundary for app integration.

Text sessions can stop yielding future response chunks after an interrupt request is observed, but this does not guarantee provider-level cancellation of an already-running LLM request.

Expected app-facing behavior:

- keeps the session object usable
- returns whether the interrupt request was accepted
- may stop streaming output at a chunk boundary
- does not guarantee hard cancellation of active provider requests
- does not imply TTS queue cancellation
- does not imply realtime voice barge-in support

`session.info.supports_interrupt` means that this stable public method is available. It does not mean hard cancellation is supported.

## App-facing event callbacks

v4.0.0 exposes minimal app-facing callbacks on text sessions:

```python
session.on_event(callback)
session.on_state_change(callback)
```

These callbacks are intended for external application code.

They are separate from internal plugin hooks and should not require apps to import `core`, `plugins`, runtime objects, provider implementations, STT/TTS, or VTS modules.

### `on_event(callback)`

Registers a callback for app-facing session events.

```python
def handle_event(event):
    print(event.type)
    print(event.data)

session.on_event(handle_event)
```

Current text session event types:

- `response_started`
- `response_chunk`
- `response_completed`
- `reset`
- `interrupt_requested`
- `error`

### `on_state_change(callback)`

Registers a callback for app-facing session state changes.

```python
def handle_state_change(event):
    print(event.old_state)
    print(event.new_state)

session.on_state_change(handle_state_change)
```

Current text session states:

- `idle`
- `responding`
- `interrupted`
- `error`

### Boundary notes

App-facing events are best-effort notifications for external apps.

They do not expose internal runtime state, plugin hooks, provider objects, STT/TTS clients, VTS clients, or the plugin manager.

In v4.0.0, these callbacks apply to the text facade only.

## Error boundary

Catch public facade errors at the app boundary:

```python
try:
    session = create_text_chat_session(provider="openai", model="gpt-6-luna")
    response = session.ask("Hello.")
except FacadeError as exc:
    print(f"Framework integration error: {exc}")
```

Public facade errors are:

- `FacadeError`
- `FacadeConfigError`
- `FacadeProviderError`

## What apps should not depend on

External apps should not depend on:

- `RuntimeConfig` shape
- internal route/fallback provider details
- provider implementation classes
- runtime session loop internals
- STT/TTS/VTS internals through app-facing facades
- provider voice IDs, API keys, model IDs, or provider-specific TTS parameters
- internal plugin hooks as the main app integration API

Those details may change across framework versions.

## Public voice output boundary

v5.0.0 adds a separate provider-neutral voice output boundary for host apps such as Daily Rhythm Companion. Apps request voice output through FW public types and do not own provider-specific implementation details.

```python
from framework import VoiceOutputRequest, create_voice_output_session

session = create_voice_output_session(
    default_voice_profile_id="gentle_mina_default",
)

result = session.create_output(
    VoiceOutputRequest(
        text="今日は少し早めに休むとよさそうです。",
        voice_profile_id="gentle_mina_default",
        requested_audio_format="mp3",
        utterance_purpose="daily_advice",
        language_code="ja",
    )
)
```

The app-facing request should contain only FW-level voice output intent:

- `text`
- `voice_profile_id`
- `requested_audio_format`
- `utterance_purpose`
- `language_code`

FW owns and hides:

- provider selection
- provider voice IDs
- API keys
- model IDs
- provider-specific request parameters
- provider SDK calls
- local playback and temporary audio implementation details

Without explicit real TTS configuration, the public result is expected to be safe unavailable:

```python
result.request_state == "unavailable"
result.audio_ready is False
```

When a supported provider is configured but the FW execution guard is closed, the public result is expected to be safe skipped:

```python
result.request_state == "skipped"
result.audio_ready is False
```

These unavailable/skipped states are useful for app integration and smoke tests, but they are not real TTS evidence. Real DRC Web evidence still requires Web UI playback confirmation, screenshot/private evidence handling, marker-only evidence JSON, and acceptance validator success.

Run the DRC-style app example with no provider credentials:

```powershell
python examples/app_voice_output_integration.py
```

The example demonstrates that the app passes `VoiceOutputRequest` and keeps provider voice IDs, API keys, model IDs, and provider-specific options FW-side.

Before any configured real TTS run, use the FW opt-in and execution guard checks:

```powershell
python scripts/smoke_voice_output_real_tts_opt_in_boundary.py
python scripts/smoke_voice_output_real_provider_execution_guard.py
```

See `voice_output_real_tts_opt_in_checklist.md` for the real TTS opt-in layers and evidence rules. See `voice_output_real_provider_execution_guard.md` for the final `FRAMEWORK_VOICE_OUTPUT_ALLOW_PROVIDER_EXECUTION=1` guard. Passing these FW checks means the boundary is ready for a deliberate configured real run; it does not mark DRC `real_tts_web_audio_output` as accepted.

## Text facade scope

`create_text_chat_session()` remains text-only. Voice output is available through the separate `create_voice_output_session()` boundary, not through the text chat session.

Supported:

- text input
- text output
- optional direct provider/model selection
- public session metadata
- public facade error classes
- streaming through `ask_stream()`
- reset through `reset()`
- limited interrupt boundary through `interrupt()`
- app-facing callbacks through `on_event()` and `on_state_change()`

Not supported through this facade yet:

- voice input
- Live2D / VTube Studio control
- full interactive runtime loop
- provider-level hard cancellation of active LLM requests
- TTS queue cancellation or realtime voice barge-in
- full voice session facade

Use `main.py` or the preset run scripts for full runtime behavior beyond the public text and voice-output boundaries.

## Planned or evaluated session operations

The following operation is planned or being evaluated after the current v4.0.0 text session boundary:

```python
session.close()
```

This operation should not imply full realtime voice behavior in v4.0.0.

## Public constructor policy

The public constructor for v4.0.0 is:

```python
create_text_chat_session(...)
```

The following constructor is a future candidate, not a v4.0.0 public API:

```python
create_character_session(...)
```

External apps should not depend on `create_character_session()` until it is explicitly documented as stable.

## Future note - Voice-friendly output policy

A future version may add a framework-level output policy for TTS-enabled sessions.

The goal would be to make LLM responses easier for speech synthesis to read aloud.
This should be treated as output-quality guidance, not character personality.

The policy should avoid unnecessary symbols, dense Markdown, tables, and excessive abbreviations while preserving code, commands, file paths, URLs, environment variable names, and proper nouns when necessary.

This should be enabled only when audio/TTS output is active.

## Voice output artifact result contract

Apps should treat `VoiceOutputResult` as the only public handoff shape for app-facing TTS.

Important fields:

- `request_state`: public lifecycle state such as `unavailable`, `skipped`, `rejected`, `generated`, or `failed`
- `audio_ready`: whether app playback may proceed
- `audio_format`: normalized format such as `mp3`
- `audio_url`: FW-provided Web audio URL when available
- `audio_artifact_ref`: opaque FW-owned artifact reference when URL hosting is not available
- `public_metadata`: app-safe metadata only

Apps must not infer provider identity from artifact paths or metadata. They should branch like this:

```python
if not result.audio_ready:
    show_unavailable(result.message)
elif result.audio_url:
    play_url(result.audio_url)
elif result.audio_artifact_ref:
    request_fw_artifact_playback(result.audio_artifact_ref)
else:
    report_contract_error()
```

The v5.0.0 result contract is documented in `voice_output_artifact_result_contract.md` and checked by:

```powershell
python scripts/smoke_voice_output_artifact_result_contract.py
```

The configured-provider execution guard is documented in `voice_output_real_provider_execution_guard.md` and checked by:

```powershell
python scripts/smoke_voice_output_real_provider_execution_guard.py
```

This still does not complete DRC real TTS evidence. DRC must keep `real_tts_web_audio_output` as `NOT_ACCEPTED` until its Web UI playback evidence workflow validates.

## Host app voice output integration handoff

General host apps should use the same v5.0.0 handoff policy as the DRC reference integration target. The policy is documented in `host_app_voice_output_integration_handoff.md` and checked by:

```powershell
python scripts/smoke_voice_output_host_app_handoff.py
```

The handoff keeps app code provider-neutral:

- import voice output only from `framework`
- pass only `VoiceOutputRequest` app intent fields
- treat `voice_profile_id` as a FW-level profile, not a provider voice ID
- branch on `VoiceOutputResult.audio_ready`, `audio_url`, and `audio_artifact_ref` only
- treat `unavailable`, `skipped`, `rejected`, and `failed` as non-playable states
- count only a generated result with exactly one handoff as app-playable output

This is a host app integration contract, not DRC evidence acceptance. DRC still needs its separate Web UI playback evidence workflow after integrating through the FW public boundary.

## v5.0.0 voice output release readiness

v5.0.0 release readiness is defined as a mock-safe public voice output boundary release. The release can be ready while real provider execution and DRC Web audio evidence remain separate follow-up workflows.

Application integrations should keep the following boundary in place:

- app code imports from `framework` only
- app code passes provider-neutral `VoiceOutputRequest` fields only
- FW owns provider selection, API keys, provider voice IDs, model IDs, provider SDK calls, and artifact handling
- `unavailable` and `skipped` results are readiness states, not playable audio evidence
- DRC `real_tts_web_audio_output` remains `NOT_ACCEPTED` until DRC validates Web UI playback evidence through the FW public boundary

Run the release readiness smoke before cutting v5.0.0:

```powershell
python scripts/smoke_voice_output_host_app_handoff.py
python scripts/smoke_voice_output_v500_release_readiness.py
```

See `voice_output_v500_release_readiness_checklist.md` for the full release readiness checklist.

## v5.5.0 candidate host-app motion contract

The host-app motion boundary is Framework-root-only:

```python
from framework import (
    MotionRequest,
    MotionResult,
    create_motion_session,
)
```

FW owns adapter configuration, provider dependency loading, connection and
authentication state, token handling, model readiness, request serialization,
timeouts, cleanup, exception normalization, and public-safe event/result
mapping.

Host apps, including DRC, must not:

- import `framework.motion` or `framework.motion_session` directly;
- import `live2d`, plugins, internal adapters, or pyvts;
- implement a VTube Studio WebSocket client;
- generate, read, update, or delete VTS token files;
- process raw VTS request/response payloads;
- receive pyvts/WebSocket objects, internal hotkey IDs, private endpoints, raw
  exceptions, credentials, or private model paths.

The current v5.4.0 MotionSession is mock-safe and real-adapter
`not_implemented`. FW-VTS-0a reserves a v5.5.0 candidate line but does not
authorize real provider execution.

DRC RT-7 stop rule:

```text
Do not begin DRC real-motion integration until FW-VTS-0f is accepted,
a Framework real-motion adapter is released, and the root-public contract is
fixed.
```

<!-- FW-RT6-0b-A-PUBLIC-API-MANIFEST:BEGIN -->
## Canonical public import inventory

Host applications continue to import supported SDK contracts from `framework`.
The exact ordered root-public inventory is maintained by
`framework.public_api.PUBLIC_API_NAMES` and exposed by `framework.__all__`.

This change is an SDK hygiene checkpoint, not a host migration. Existing
imports remain valid, including the frozen provider-specific OpenAI voice-input
compatibility exports. Those compatibility exports stay lazy and do not cause
provider SDK import or provider execution during ordinary application startup.

Host applications should continue to prefer provider-neutral contracts such as:

```python
from framework import (
    create_text_chat_session,
    create_voice_input_session,
    create_voice_output_session,
    create_realtime_session,
    create_motion_session,
)
```

New provider-specific names must not be added to the root-public API without a
separate exact contract review. Future provider integrations should use
provider-neutral factories and capability/result contracts.

```text
checkpoint: FW-RT6-0b Control A
runtime behavior changed: False
provider execution: False
network execution: False
DRC or other host repository changes required: False
```
<!-- FW-RT6-0b-A-PUBLIC-API-MANIFEST:END -->

<!-- FW-RT6-0b-B-VOICE-OUTPUT-SESSION-HYGIENE:BEGIN -->
## Voice-output lifecycle compatibility

Host applications keep the existing method-based voice-output contract:

```python
session = create_voice_output_session()
info = session.info()
result = session.speak(request)
session.close()
```

`info` remains a method. `close()` and `dispose()` are idempotent, and context
manager exit closes the session. Calls to `create_output()` or `speak()` after
close return the same safe `session_closed` result and never expose playable
audio.

This cleanup removes duplicate internal method definitions only. Host code does
not need to change, and no provider, network, microphone, audio playback, VTS,
or host-application repository operation is performed by the checkpoint.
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
## Resource-root integration contract

Host applications do not need to change CWD or prepend the checkout to
`sys.path` for preset and character resource lookup. A host-owned resource tree
may be selected explicitly with keyword-only `project_root`; provider secrets
and provider configuration are not read from that argument.

Voice-output artifact precedence remains explicit `artifact_dir`, environment
override, explicit project root, then a framework-owned system temporary root.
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
## Realtime phase and terminal outcome separation

For v6 realtime integration, applications should use `RealtimePhase` to observe
transient session progress and `TurnOutcome` to interpret a terminal turn result.

```text
session.phase:
RealtimePhase | None

result.outcome:
TurnOutcome

closed session phase:
None
```

The accepted v5 `RealtimeState` properties and event values remain compatible,
but applications should not use terminal `RealtimeState` values as the canonical
v6 phase model. Invalid internal phase regressions produce the public-safe
`LifecycleTransitionError`; provider exceptions and payloads are not required at
the host boundary.

`RealtimeEvent` still uses the legacy state mapping in this control. Event phase,
sequence, generation, terminal flag, and typed payload integration remain
FW-RT6-1c.
<!-- FW-RT6-1b-C-REALTIME-PHASE-ADOPTION:END -->

<!-- FW-RT6-1c-A-TYPED-PAYLOADS:BEGIN -->
## Host-app typed realtime payload guidance

Applications may import the v6 payload models from `framework` and branch on
`RealtimeEventPayloadKind` instead of parsing provider-specific dictionaries.

```python
from framework import TranscriptEventPayload

payload = TranscriptEventPayload(
    text="hello",
    is_final=True,
    confidence=0.9,
)
public_value = payload.as_dict()
```

```text
baseline head: 285e546d7065eee24d144a4fc39da82d3097bd1f
public payload mapping: immutable / JSON-safe
provider SDK object required: False
provider payload parsing required: False
local artifact path accepted: False
RealtimeEvent integration: DEFERRED TO CONTROL B
RealtimeSession emission integration: DEFERRED TO CONTROL D
```

Applications must not treat `AudioEventPayload.artifact_ref` as a filesystem
path. Runtime callbacks continue to use the existing `RealtimeEvent` contract
until later FW-RT6-1c controls adopt the v6 envelope.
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
## Host-app v5 event compatibility adapter

Applications may explicitly project a canonical event before invoking legacy
handlers:

```python
legacy_event = event.to_v5()
if legacy_event is not None:
    legacy_handler(legacy_event.as_dict())
```

```text
checkpoint: FW-RT6-1c Control C
baseline head: 532d7852bfe9370514180800a84bfc0a8e13fa9c
identity v5 event returns same object: True
unmapped event returns None: True
legacy dictionary keys: 10 / SAME ORDER
canonical on_event wiring: DEFERRED TO CONTROL D
on_legacy_event wiring: DEFERRED TO CONTROL D
provider payload parsing required: False
```

`TURN_CANCELLED` and `TURN_REJECTED` remain distinct canonical v6 meanings.
Their v5 projections use the available interrupted and failed event categories,
while preserving the typed lifecycle payload and public error code.
<!-- FW-RT6-1c-C-V5-EVENT-ADAPTER:END -->

<!-- FW-RT6-1c-D-ORDERED-EVENT-ADOPTION:BEGIN -->
## Host-app ordered realtime event integration

New host applications register `on_event` and consume the canonical ordered
stream. Applications that still require the v5 vocabulary register
`on_legacy_event`; the Framework performs the explicit lossy projection and does
not promote partial or unmapped events into legacy completion categories.

Host applications must use `EventSequence` as the authoritative ordering value.
Timestamps are diagnostic public values and do not replace sequence ordering. A
completed admitted turn uses one stable `GenerationId`; the next admitted turn
uses a different value. Session-only and rejected-before-admission events have no
generation.

```text
canonical completed turn:
TURN_STARTED -> LISTENING_STARTED -> LISTENING_COMPLETED -> TRANSCRIPT_FINAL
-> RESPONSE_STARTED -> RESPONSE_COMPLETED -> SYNTHESIS_STARTED
-> SYNTHESIS_COMPLETED -> TURN_COMPLETED

legacy projection:
TURN_STARTED -> VOICE_INPUT_STARTED -> VOICE_INPUT_COMPLETED
-> TEXT_CHAT_STARTED -> TEXT_CHAT_COMPLETED -> VOICE_OUTPUT_STARTED
-> VOICE_OUTPUT_COMPLETED -> TURN_COMPLETED
```

```text
checkpoint: FW-RT6-1c Control D
baseline head: 007e1577a18c92a1dafdf9ede814b97dc2d0a05c
on_event canonical events: True
on_legacy_event mapped v5 events only: True
sequence session lifetime: True
sequence reset between turns: False
generation stable within admitted turn: True
generation absent before admission: True
typed payload by canonical runtime category: True
automatic timestamp and monotonic_timestamp: True
terminal registry / duplicate suppression: DEFERRED
automatic stale-result rejection: DEFERRED
bounded event queue / overflow runtime: DEFERRED
provider partial transcript / response delta callbacks: DEFERRED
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
## v6.0.0 stable realtime stage protocol package

Host integration code may use the explicitly stable public package
`framework.realtime_stage` for protocol typing and fake composition boundaries.
The package provides provider-neutral stage context/result envelopes plus four
stage protocols with one common lifecycle vocabulary:

```text
preflight
capability
start
cancel
close
```

The stage context carries `session_id`, `turn_id`, and `generation_id`. Requests,
results, and capability snapshots are existing Framework public models; provider
clients, raw payloads, provider-specific cancellation handles, credentials, and
private paths are not public protocol inputs or outputs.

Control A does not change `create_realtime_session`, does not inject or execute a
stage, and does not add the stage names to the 121-name root-public surface.
RealtimeSession injection remains deferred to Control B.

```text
checkpoint: FW-RT6-3a Control A
status: IMPLEMENTED / AWAITING_REVIEW
stable public package: framework.realtime_stage
root-public names: 121 / UNCHANGED
RealtimeSession injection: DEFERRED / Control B
real provider execution: False
network / microphone / playback / real VTS execution: False
Control B: NOT_AUTHORIZED
commit / push: NOT_AUTHORIZED
```
<!-- FW-RT6-3a-A-STAGE-PROTOCOL-FOUNDATION:END -->


<!-- FW-RT6-3a-B-STAGE-INJECTION:BEGIN -->
## v6.0.0 app-facing realtime stage injection boundary

Applications may pass provider-neutral stage implementations through the four
new keyword-only `create_realtime_session(...)` slots defined by FW-RT6-3a
Control B. The implementations must satisfy the corresponding stable protocol
from `framework.realtime_stage`; provider clients, provider-specific cancellation
handles, raw payloads, credentials, and private paths are not factory arguments.

Construction validates protocol shape and stage identity only. It does not call
`preflight()`, `capability()`, `start()`, or `cancel()`. The current mock
`run_turn()` path also does not execute injected stages. Session close owns one
best-effort `close()` attempt per injected stage and records failures only in
count-only diagnostics.

```text
checkpoint: FW-RT6-3a Control B
baseline head: af474e2ceec9988bec1b7e7fadfe2d4037774597
status: IMPLEMENTED / AWAITING_REVIEW
stage injection: PROVIDER-NEUTRAL
fake stage injection: PASS
factory signature change: ADDITIVE / KEYWORD-ONLY
raw injected implementation exposure: False
stage lifecycle execution during construction: False
stage execution during current run_turn: False / DEFERRED
root-public names: 121 / UNCHANGED
provider SDK root import: False
real provider execution: False
real orchestration: False
network / microphone / playback / real VTS execution: False
Control C: NOT_AUTHORIZED
commit / push: NOT_AUTHORIZED
```
<!-- FW-RT6-3a-B-STAGE-INJECTION:END -->

<!-- FW-RT6-3b-A-DETERMINISTIC-FAKE-RUNTIME:BEGIN -->
## v6.0.0 deterministic fake realtime controller

Test and validation code may explicitly import
`framework.realtime_fake_runtime` to reproduce provider-free ordering and fault
scenarios. The package provides an integer-tick fake clock/scheduler, stage
pause/resume, artificial delay, late-completion injection, duplicate-terminal
injection, cancellation-timeout injection, queue-overflow injection, and an
exact deterministic trace assertion helper.

The package is not imported by `framework` root and does not change the
121-name root-public surface. It does not use wall-clock sleep, background
threads, network access, provider SDKs, microphone input, playback, or real
VTube Studio. Control A does not connect the controller to
`RealtimeSession`, the generation gate, or the terminal registry; that adoption
and aggregate acceptance remain deferred to separately authorized work.

```text
checkpoint: FW-RT6-3b Control A
baseline head: dc02a13b98cb6fd7a8ff300366dac77b9b6f5873
status: IMPLEMENTED / AWAITING_REVIEW
explicit package: framework.realtime_fake_runtime
fake clock / scheduler: True
stage pause / resume: True
artificial delay: True
late completion injection: True
duplicate terminal injection: True
cancellation timeout injection: True
queue overflow injection: True
deterministic event trace assertion helper: True
race reproducible: True
root-public names: 121 / UNCHANGED
RealtimeSession orchestration changed: False
provider SDK / network / microphone / playback / real VTS execution: False
Control B: NOT_AUTHORIZED
commit / push: NOT_AUTHORIZED
```
<!-- FW-RT6-3b-A-DETERMINISTIC-FAKE-RUNTIME:END -->

<!-- FW-RT6-3b-B-GATE-TERMINAL-ADOPTION:BEGIN -->
## v6.0.0 deterministic fake-runtime gate/terminal adoption

Validation code may explicitly use
`framework.realtime_fake_runtime.DeterministicRealtimeRaceHarness` to drive the
accepted `RealtimeGenerationGate` and `RealtimeTerminalRegistry` with the
deterministic fake controller. Late completion injection is classified by the
actual generation gate, and duplicate terminal injection is classified by the
actual terminal registry.

This is provider-free test-support adoption. It does not execute injected
`RealtimeSession` stages, replace the mock `run_turn()` path, emit fake trace
records through the realtime event hub, or claim production orchestration.

```text
checkpoint: FW-RT6-3b Control B
baseline head: c3999bd16b2d6104fc90d6282da9a60c84068875
status: IMPLEMENTED / AWAITING_REVIEW
explicit package: framework.realtime_fake_runtime
deterministic race harness: DeterministicRealtimeRaceHarness
RealtimeGenerationGate adoption: True
RealtimeTerminalRegistry adoption: True
late completion classified by actual gate: True
duplicate terminal classified by actual registry: True
race reproducible: True
root-public names: 121 / UNCHANGED
RealtimeSession orchestration changed: False
event-hub trace projection: DEFERRED
provider SDK / network / microphone / playback / real VTS execution: False
tasklist checkboxes changed: False
aggregate FW-RT6-3b acceptance: DEFERRED
Control C: NOT_AUTHORIZED
commit / push: NOT_AUTHORIZED
```
<!-- FW-RT6-3b-B-GATE-TERMINAL-ADOPTION:END -->

<!-- FW-RT6-6a-A-VOICE-SYNTHESIS-PROTOCOL:BEGIN -->
## v6.0.0 voice-synthesis generation typing boundary

Host applications continue to use the existing root voice-output session API.
Framework composition/test code that needs generation-level typing may
explicitly import `framework.realtime_voice_output`.

The additive protocol keeps provider details outside application-visible
correlation:

```text
Framework correlation:
session_id / turn_id / generation_id / SynthesisWorkId

provider adapter input:
VoiceOutputRequest only

provider receives Framework correlation IDs:
False

active generation exposes request text/provider/artifact:
False
```

`RealtimeVoiceOutputCapability.generation_cancel_supported` and
`provider_hard_cancel_supported` remain the canonical capability facts.
Cooperative cancel acceptance never implies provider hard-cancel completion.
Control A does not wire a provider adapter, execute TTS, create a queue, perform
playback, or change the existing root-public voice-output API.

```text
checkpoint: FW-RT6-6a Control A
status: IMPLEMENTED / AWAITING_REVIEW
root-public names: 127 / UNCHANGED
Control B provider/stage adoption: DEFERRED / NOT_AUTHORIZED
commit / push: NOT_AUTHORIZED
```
<!-- FW-RT6-6a-A-VOICE-SYNTHESIS-PROTOCOL:END -->

<!-- FW-RT6-6a-B-PROVIDER-ACTIVE-ADOPTION:BEGIN -->
## v6.0.0 voice-synthesis provider adoption and active work observability

FW-RT6-6a Control B keeps host applications on the existing root voice-output
session API. Framework composition may use the accepted
`framework.realtime_voice_output` protocols while the existing internal
voice-output adapters now supply provider-neutral `RealtimeVoiceOutputCapability`
facts.

The reference synthesis stage owns an opaque `SynthesisWorkId` and a thread-safe
`active_generation` snapshot containing only correlation context plus that work
ID. Request text, provider details, artifact data, and provider handles remain
private.

Control B does not claim cancellation that does not exist in the current
provider boundary:

```text
generation_cancel_supported = False
provider_hard_cancel_supported = False
active matching cancel -> UNSUPPORTED
provider/network/microphone/playback/real VTS execution: False
root-public names: 127 / UNCHANGED
```

Pending queue control, active cancellation execution, artifact invalidation, and
host playback stop remain FW-RT6-6c/6d/6e responsibilities.

```text
checkpoint: FW-RT6-6a Control B
baseline head: 5a509c9ddc18cd55dc84b264193bab973c176ee6
status: IMPLEMENTED / AWAITING_REVIEW
stable exports changed: False
Control C: NOT_AUTHORIZED
commit / push: NOT_AUTHORIZED
```
<!-- FW-RT6-6a-B-PROVIDER-ACTIVE-ADOPTION:END -->

<!-- FW-RT6-6b-A-OPAQUE-ARTIFACT-STORE:BEGIN -->
## FW-RT6-6b Control A — opaque voice artifact store foundation

Voice output artifact storage now has an explicitly stable provider-neutral
package:

```text
framework.voice_artifacts
```

Control A does not re-export the package from the `framework` root.

```text
root-public names: 127 / UNCHANGED
```

The stable package defines `VoiceArtifactId`, `VoiceArtifactState`,
`VoiceArtifactRecord`, and `VoiceArtifactStore`. Framework-owned artifact IDs use
only this opaque format:

```text
fw_voice_artifact_<32 lowercase hex>
```

Host applications must treat `VoiceArtifactRef.artifact_id` as an opaque value.
It is not a local path, `file://` URL, provider object, provider identifier, or
storage implementation key that callers may parse.

`VoiceArtifactStore` separates internal storage from the public reference and
fixes provider-neutral `store`, `resolve`, `open`, `delete`, `expire`, and
`bind_generation` operations. `open()` is valid only while the artifact record is
`valid`; expired and deleted artifacts are not playable through the store.

Provider adapters still receive only `VoiceOutputRequest`. They do not receive
session, turn, generation, or synthesis-work identities. Generation association
is a Framework orchestration operation through `bind_generation()` and does not
change the accepted FW-RT6-6a provider-adapter protocol.

Control A does not yet replace the current real-provider local-path handoff.
Provider adoption and `str(artifact_path)` removal remain FW-RT6-6b Control B.
Pending queue behavior, active generation cancellation/invalidation, and host
playback remain FW-RT6-6c/6d/6e.
<!-- FW-RT6-6b-A-OPAQUE-ARTIFACT-STORE:END -->

<!-- FW-RT6-6c-A-BOUNDED-PENDING-QUEUE:BEGIN -->
## FW-RT6-6c Control A — bounded pending voice-output queue foundation

FW-RT6-6c Control A adds the explicitly stable provider-neutral package
`framework.realtime_voice_output_queue`. It is not re-exported from the
`framework` root, so the root-public surface remains 127 names.

The queue owns pending synthesis work only. Each accepted item has Framework
session / turn / generation context plus an opaque `SynthesisWorkId`; request
text remains private to the concrete queue entry and is absent from public
pending snapshots.

`max_pending_depth` is fixed per queue instance. Admission returns a typed
`VoiceSynthesisEnqueueResult`. A full queue returns `REJECTED_FULL`, leaves all
already pending work unchanged, and emits one typed `VoiceSynthesisQueueEvent`
overflow diagnostic to the configured component callback. The caller therefore
receives a typed rejection even if the diagnostic callback itself fails.

`clear_pending()` clears pending items only and always reports
`active_generation_cancelled=False`. It does not cancel active synthesis, apply
provider hard cancel, invalidate completed artifacts, suppress future delivery,
or stop host playback.

Control A does not execute a synthesis stage or provider. Queue-to-stage work-ID
handoff and explicit active/pending composition remain Control B work.

```text
checkpoint: FW-RT6-6c Control A
baseline head: 3bdd196c34d2ffd3eaa2dfc30cc39cf22aa34409
FW-RT6-6c exact contract review: COMPLETED
status: IMPLEMENTED / AWAITING_REVIEW
stable package: framework.realtime_voice_output_queue
root-public names: 127 / UNCHANGED
active generation cancellation: False / DEFERRED FW-RT6-6d
provider/network/microphone/playback/real VTS execution: False
Control B: NOT_AUTHORIZED
commit / push: NOT_AUTHORIZED
```
<!-- FW-RT6-6c-A-BOUNDED-PENDING-QUEUE:END -->

<!-- FW-RT6-6c-B-PENDING-ACTIVE-HANDOFF:BEGIN -->
## FW-RT6-6c Control B — pending-to-active voice synthesis handoff

The accepted bounded pending queue now composes with the accepted concrete
provider-neutral synthesis stage without expanding either stable protocol.
`BoundedVoiceSynthesisPendingQueue.handoff_next()` is a reference-only helper on
the non-stable concrete queue implementation.

The oldest pending entry leaves the queue only after the concrete stage claims
its exact enqueue-time `SynthesisWorkId`. During provider execution the item is
therefore active/stage-owned and is no longer pending/queue-owned. The result
envelope preserves the same context and work identity.

A closed or already-active stage rejects the claim before the FIFO is mutated.
Pending clear remains queue-only and cannot cancel or alter active synthesis.
Generation cancellation, artifact invalidation, future-delivery suppression,
and host playback remain later boundaries.

```text
checkpoint: FW-RT6-6c Control B
baseline head: 820056ff897e7bfdcfa20c3f7d4b14df0633c3b1
Control A: COMPLETED / VERIFIED / ACCEPTED / COMMITTED / PUSHED / CLOSED
status: IMPLEMENTED / AWAITING_REVIEW
root-public names: 127 / UNCHANGED
queue stable exports: 8 / UNCHANGED
voice synthesis stable exports: 7 / UNCHANGED
Control C: NOT_AUTHORIZED
commit / push: NOT_AUTHORIZED
```
<!-- FW-RT6-6c-B-PENDING-ACTIVE-HANDOFF:END -->

<!-- FW-RT6-6d-A-TYPED-CANCEL-RESULT:BEGIN -->
## FW-RT6-6d Control A — app integration cancellation-result typing

Host applications continue to use the existing root voice-output APIs. Advanced
Framework integration code may explicitly inspect
`framework.realtime_voice_output.VoiceSynthesisCancelResult` when composing the
v6 realtime voice-output control boundary.

The typed result now distinguishes cooperative request/completion, timeout,
provider hard-cancel applied versus unsupported, artifact invalidation, and
future-delivery suppression. These fields are truthful result vocabulary only in
Control A; the current concrete stage still returns `UNSUPPORTED` for a matching
active synthesis cancel.

```text
checkpoint: FW-RT6-6d Control A
baseline head: 3613056b798bd0a46ecee87a252ed5f36156a67d
root-public names: 127 / UNCHANGED
VoiceSynthesisStage signature changed: False
provider adapter signature changed: False
active cancel execution: False
provider hard cancel capability changed: False
artifact invalidation execution: False
future delivery suppression execution: False
host playback changed: False
Control B: NOT_AUTHORIZED
commit / push: NOT_AUTHORIZED
```
<!-- FW-RT6-6d-A-TYPED-CANCEL-RESULT:END -->

<!-- FW-RT6-6d-B-CANCEL-INVALIDATION-ADOPTION:BEGIN -->
## FW-RT6-6d Control B — cooperative voice-output cancellation adoption

FW-RT6-6d Control B adopts the accepted typed cancellation vocabulary in one
Framework-owned reference control boundary. Host applications remain on the
existing root APIs; the new cancelable reference stage and output controller are
internal implementation helpers and are not added to the 127-name root surface.

The reference boundary keeps provider cancellation truth separate from
Framework-cooperative suppression:

```text
active cooperative cancel: IMPLEMENTED
bounded completion wait: IMPLEMENTED
provider hard cancel applied: False
provider hard cancel unsupported: True
completed FW artifact invalidation: IMPLEMENTED
late/future audio handoff after cancel: SUPPRESSED
late completion freshness: existing RealtimeGenerationGate
pending clear vs active cancel: DISTINCT
host playback stop: NOT_IMPLEMENTED / FW-RT6-6e
```

The provider adapter protocol remains correlation-free and unchanged. Current
provider capabilities continue to report provider hard cancel as unsupported.
`RealtimeSession` real-runtime orchestration remains unchanged; guarded real TTS
composition is still later roadmap work.

```text
checkpoint: FW-RT6-6d Control B
baseline head: 5e26f29847a357225a29c724c6014aa15ff1c83d
status: IMPLEMENTED / AWAITING_REVIEW
exact change surface: 6 files
root-public names: 127 / UNCHANGED
stable voice exports: 7 / UNCHANGED
stable artifact exports: 4 / UNCHANGED
stable queue exports: 8 / UNCHANGED
provider/network/microphone/playback/real VTS execution: False
FW-RT6-6d tasks: 0 / 7 CLOSED
Control C: NOT_AUTHORIZED
commit / push: NOT_AUTHORIZED
```
<!-- FW-RT6-6d-B-CANCEL-INVALIDATION-ADOPTION:END -->

<!-- FW-RT6-6e-A-HOST-PLAYBACK-FOUNDATION:BEGIN -->
## FW-RT6-6e Control A — playback ownership / host-stop coordination contract

Host applications that consume a voice-output artifact own playback when
`RealtimeVoiceOutputCapability.playback_ownership == "host"`.

The Framework may represent a request for the host to stop that playback through
the canonical v6 `PLAYBACK_STOP_REQUESTED_TO_HOST` event. A host may optionally
acknowledge receipt through `PLAYBACK_STOP_ACKNOWLEDGED_BY_HOST`.

Neither event is proof that speakers, browser audio, platform media playback, or
another host-owned playback engine has physically stopped.

```text
host stop request received:
physical stop success = NOT IMPLIED

host acknowledgement received:
physical stop success = NOT IMPLIED

FW artifact invalidated:
physical stop success = NOT IMPLIED
```

Applications must therefore treat artifact invalidation and playback stopping as
separate facts. Control A defines the typed contract only; runtime coordination
is deferred to FW-RT6-6e Control B.
<!-- FW-RT6-6e-A-HOST-PLAYBACK-FOUNDATION:END -->

<!-- FW-RT6-6e-B-HOST-PLAYBACK-ADOPTION:BEGIN -->
## FW-RT6-6e Control B — app host playback coordination

When the detailed voice-output capability reports:

```text
playback_ownership = host
host_playback_stop_request_supported = True
```

an app should treat `PLAYBACK_STOP_REQUESTED_TO_HOST` as a request to its own
playback layer. The app may optionally report receipt through
`RealtimeSession.acknowledge_host_playback_stop()`.

Acknowledgement is not a speaker/media-engine stop confirmation. Apps that need a
separate physical-stop result must keep that result in their own host playback
layer until a later explicit Framework contract defines otherwise.

The Framework may emit `AUDIO_INVALIDATED` after its accepted artifact lifecycle
control invalidates a Framework-owned artifact. Apps must still separately stop
already-buffered or already-downloaded host playback.
<!-- FW-RT6-6e-B-HOST-PLAYBACK-ADOPTION:END -->

<!-- FW-RT6-7a-A-VOICE-INPUT-CORRECTION:BEGIN -->
## FW-RT6-7a Control A — voice-input host integration correction

Host applications may treat the OpenAI real-STT executor as an implemented
Framework capability when the explicit public configuration guards pass. This
does not mean the Framework has probed the optional SDK, network, credentials,
or provider service during capability inspection.

```text
executor implementation available:
True for OpenAI

runtime probe performed:
False

provider execution performed:
False
```

The public `VoiceInputSession` now exposes stable session identity and an
additive canonical realtime-event callback scaffold. Turn/generation correlation
is Framework-owned. Existing mapping callbacks remain compatible.

Control A does not yet make the session choose a real provider automatically.
The default host-audio path remains fake/mock-safe unless an adapter is supplied.
Provider-neutral default fake/real composition is FW-RT6-7a Control B work.

Applications must not construct provider-native clients or infer real runtime
availability from executor implementation availability.
<!-- FW-RT6-7a-A-VOICE-INPUT-CORRECTION:END -->

<!-- FW-RT6-7a-B-PROVIDER-NEUTRAL-COMPOSITION:BEGIN -->
## FW-RT6-7a Control B — host default fake/real selection

Hosts may use `create_voice_input_session()` plus
`transcribe_audio_result()` without constructing provider-specific Framework
adapter/factory/executor objects.

The provider-neutral selection contract is:

```text
default/no real STT intent:
fake path

explicit adapter:
host-provided adapter wins

real STT intent with incomplete guards:
typed unavailable / no silent fake fallback

real OpenAI STT with all explicit guards:
Framework-owned lazy composition
```

The following gates remain separate:

```text
real_stt_enabled
allow_provider_execution
allow_provider_sdk_import
allow_provider_client_creation
allow_real_provider_execution
```

`private_credential` is an explicit secret-bearing argument and is never copied
to session info, public metadata, events, safe messages, or results.
`credential_env` remains preflight/capability input only; runtime composition
does not consume its credential value.

Host-owned FILE_PATH audio is still opened only by the accepted real executor
after all real-runtime guards pass. Framework microphone capture is not added.

FW-RT6-7b owns typed voice-input stage lifecycle/transcript events and stale
generation handling. FW-RT6-7c owns additive `VoiceInputResult` correlation and
the final v5 result/callback compatibility bridge.
<!-- FW-RT6-7a-B-PROVIDER-NEUTRAL-COMPOSITION:END -->

<!-- FW-RT6-7b-A-LIFECYCLE-PRIVACY:BEGIN -->
## FW-RT6-7b Control A — host-audio lifecycle integration

Hosts continue to own audio capture and hand one `VoiceInputAudioSource` to
`transcribe_audio_result()`. The Framework assigns one turn/generation context
for that operation and emits canonical preflight, listening start, listening
completion and final-transcript events. Non-completed results and adapter
exceptions emit a typed, safe `VOICE_INPUT_FAILED` event without changing the
existing result or exception behavior.

For a `FILE_PATH` source, the path remains an execution-private value. Public
events expose only:

```text
audio_id: opaque
source_kind: file_path
raw_audio_retained: False
audio_path_exposed: False
```

The Framework does not retain raw audio or the host audio source in session
state. Control A performs no microphone, provider, network or audio execution
during acceptance verification.

Input abort and late-transcript rejection remain Control B work. Result-level
session/turn/generation correlation remains FW-RT6-7c.
<!-- FW-RT6-7b-A-LIFECYCLE-PRIVACY:END -->

<!-- FW-RT6-7b-B-ABORT-STALE-GATE:BEGIN -->
## FW-RT6-7b Control B — host input abort and late completion handling

An app may call `VoiceInputSession.abort_input()` while
`transcribe_audio_result()` is in progress. The first call that invalidates the
active Framework generation returns `True`; a call with no active input, or a
duplicate call for the same operation, returns `False`.

The return value is a Framework admission fact only:

```text
active generation invalidated:
True

provider request hard-cancelled:
NOT IMPLIED

host microphone/capture stopped:
NOT IMPLIED
```

The host remains responsible for stopping its own capture mechanism. A provider
adapter may still finish after the abort. The session rejects that late
completion at its generation gate, returns the existing interrupted
`VoiceInputResult` to the waiting caller, emits one typed
`STALE_RESULT_DROPPED` diagnostic, and does not emit `TRANSCRIPT_FINAL` for the
retired generation.

Starting a newer voice-input operation likewise retires the earlier generation.
Only the current operation may publish its final transcript. Stale diagnostic
metadata contains safe retirement facts and never the raw audio source or a
host `FILE_PATH` value.

Apps must not interpret this control as provider hard cancellation, result-level
correlation, or unified close rejection. Additive `VoiceInputResult`
correlation and close compatibility remain FW-RT6-7c; partial streaming remains
P1 scope.
<!-- FW-RT6-7b-B-ABORT-STALE-GATE:END -->

<!-- FW-RT6-7c-A-RESULT-CORRELATION:BEGIN -->
## FW-RT6-7c Control A — host use of correlated voice-input results

Hosts may read `session_id`, `turn_id`, and `generation_id` directly from a
`VoiceInputResult` returned by `transcribe_audio_result()`. These identities
match the canonical events for that operation, including an interrupted result
whose provider completion arrived after abort or after a newer input started.

```text
result/session event correlation:
same Framework-owned IDs

adapter-supplied correlation:
replaced by session-owned IDs

legacy factory call without IDs:
preserved; correlation fields are None
```

The new fields are appended to the existing result shape. Existing factory
names, positional result fields, outcomes, error codes, safe messages and
metadata behavior remain compatible. Serialized Framework IDs are validated;
non-Framework legacy session/turn strings remain accepted for direct host
construction.

This control does not yet attach correlation to `listen_result()` or text
fallback, adapt legacy mapping callbacks from canonical v6 events, or unify
closed-session result rejection. Those remain FW-RT6-7c Control B.
<!-- FW-RT6-7c-A-RESULT-CORRELATION:END -->

<!-- FW-RT6-7c-B-COMPATIBILITY-BRIDGE:BEGIN -->
## FW-RT6-7c Control B — app result/callback compatibility bridge

Apps may correlate every open-session result-returning voice-input operation
without constructing identities. `listen_result()` and
`text_fallback_result()` now receive the same session-owned turn/generation
context already used by `transcribe_audio_result()`.

```text
open operation result:
session_id + turn_id + generation_id

post-close rejection:
session_id only; no turn or generation admitted
```

The canonical `on_realtime_event()` callback remains the v6 authority. For apps
that still use `on_event()`, the session explicitly projects the accepted legacy
mapping events from canonical preflight/failure/final/close events. Mapping
objects keep their existing `type`, `session_type`, and `payload` keys.

`listen_result()` continues to report the provider-neutral unavailable outcome
when live capture is not implemented. Text fallback continues to return a
completed result. Host-audio `transcribe_audio_result()` continues to emit no
legacy mapping callbacks, so this bridge does not invent a previously absent
host-audio callback flow.

Calling `close()` is idempotent. The first close emits exactly one canonical
`SESSION_CLOSED` and one mapped `voice_input.closed` event. All later result
operations return the same safe session-only closed rejection without emitting
another close event.

This contract does not imply provider hard cancellation, provider/network/audio
execution, Framework microphone ownership, or partial streaming. It adds no
root-public name and does not change `VOICE_INPUT_API_VERSION`. FW-RT6-7c
aggregate checkbox closure remains Control C.
<!-- FW-RT6-7c-B-COMPATIBILITY-BRIDGE:END -->

<!-- FW-RT6-8a-A-MOTION-CORRELATION:BEGIN -->
## FW-RT6-8a Control A — motion request/result correlation

An app or Framework orchestrator may attach an existing unified-turn context to
the public `MotionRequest` through two additive optional fields:

```text
turn_id: TurnId | legacy string | None
generation_id: GenerationId | serialized GenerationId | None
```

The same two fields are appended to `MotionResult`. `MotionSession` preserves
them through mock success, guarded/unavailable, preflight failure, unsupported,
closed, and VTube Studio transport-result projection paths. Existing mapping
callbacks add JSON-safe `turn_id` and `generation_id` values and keep the
existing `session_id` and `request_id` values unchanged.

When a request has no correlation context, the new request/result/event values
remain `None`. A standalone motion session does not allocate a turn or
generation. A generation requires a turn; a correlated result additionally
requires its existing session identity.

```text
MotionRequest request_id changed: False
GenerationId promoted from request_id: False
MotionResult session_id compatibility: PRESERVED
legacy MotionRequest/MotionResult positional prefix: PRESERVED
standalone correlation identity invented: False
root-public names: 127 / UNCHANGED
MotionSessionInfo.api_version: 5.5.0 / UNCHANGED
```

Control A does not add `on_realtime_event()`, allocate `EventSequence`, replace
the existing mapping callback, or change VTube Studio lifecycle-generation
suppression. Those adoption steps require one shared ordering/freshness owner
and remain Control B work.

```text
unified EventSequence bridge: DEFERRED TO CONTROL B
common stale guard / VTS suppression adoption: DEFERRED TO CONTROL B
VTS lifecycle-generation source changed: False
provider/network/audio/microphone/real VTS execution: False
FW-RT6-8a aggregate tasks: 0 / 5 CLOSED
Control B: NOT_AUTHORIZED
commit / push: NOT_AUTHORIZED
```
<!-- FW-RT6-8a-A-MOTION-CORRELATION:END -->

<!-- FW-RT6-8a-B-MOTION-COORDINATION:BEGIN -->
## FW-RT6-8a Control B — unified motion ordering and freshness

`MotionSession` now has an additive `on_realtime_event(callback)` registration
point for canonical motion events. The Framework binds the session internally to
the same provider-neutral `RealtimeEventHub` and `RealtimeGenerationGate` that
own the unified turn. The host does not construct, import, or pass either
internal owner, and the existing `create_motion_session(...)` signature remains
unchanged.

The binding is single-owner and does not create a second sequence or freshness
domain. A callback may be registered before binding; canonical delivery begins
only after the Framework owner is bound. An unbound standalone `MotionSession`
keeps the v5.5 mapping callback behavior and allocates no `EventSequence`.

For a bound session, selected existing mapping events have these canonical
counterparts on the shared sequencer:

| Motion mapping event | Canonical event |
|---|---|
| `motion.requested` | `realtime.motion.requested` |
| `motion.started` | `realtime.motion.started` |
| `motion.completed` | `realtime.motion.completed` |
| `motion.failed`, `motion.unsupported`, `motion.interrupted` | `realtime.motion.failed` |

Canonical motion events carry `MotionEventPayload`, the existing motion-session
identity, the request's optional turn/generation correlation, and the sequence
allocated by the shared hub. The v5.5 mapping callback remains sequence-free and
keeps its existing JSON-safe `session_id`, `request_id`, `turn_id`, and
`generation_id` representation.

When both request correlation IDs are present, the bound common generation gate
must admit the terminal result before it is published. `MotionSession` neither
starts nor advances the unified generation and cannot replace an unknown or
retired generation. A rejected completion becomes a correlated
`MotionOutcome.INTERRUPTED` result, emits one canonical
`realtime.stale_result.dropped` diagnostic and one legacy
`motion.interrupted` projection, and emits no completed event.

The VTube Studio transport's existing lifecycle-generation check remains the
lower-level close/late-task defense. Its result is additionally subject to the
same common gate at the motion-session boundary. Consequently a VTS completion
that arrives after unified generation retirement cannot be delivered as motion
success even when the lower transport itself was not closed. This is completion
suppression, not provider hard cancellation or a new cancel/clear API; those
capabilities remain FW-RT6-8c scope.

```text
exact Control B surface: 7 files
unified EventSequence owner: shared RealtimeEventHub / PASS
separate local motion sequencer: False / PASS
common freshness owner: shared RealtimeGenerationGate / PASS
MotionSession starts or advances unified generation: False / PASS
late motion completion delivered: False / PASS
VTS lifecycle-generation guard replaced: False / PASS
legacy mapping callback sequence field added: False / PASS
create_motion_session signature changed: False / PASS
root-public names: 127 / UNCHANGED
MOTION_API_VERSION: 5.5.0 / UNCHANGED
provider/network/audio/microphone/real VTS execution: False / PASS
FW-RT6-8a aggregate tasks: 0 / 5 CLOSED
Control B status: IMPLEMENTED / AWAITING_REVIEW
Control C aggregate review: DEFERRED
FW-RT6-8b / FW-RT6-8c: NOT_AUTHORIZED
commit / push: NOT_AUTHORIZED
```
<!-- FW-RT6-8a-B-MOTION-COORDINATION:END -->

<!-- FW-RT6-8b-A-MOTION-LIFECYCLE-HOOK:BEGIN -->
## FW-RT6-8b Control A — provider-neutral motion lifecycle hook

Control A adds the stable explicit package `framework.motion_lifecycle`. It
defines a host/plugin extension contract and an isolated invocation boundary;
it does not adopt the hook in `RealtimeSession` or execute a motion stage.

```python
from framework import MotionRequest
from framework.motion_lifecycle import (
    MotionLifecycleNotification,
    MotionLifecycleSignal,
)


def character_motion(notification: MotionLifecycleNotification):
    if notification.signal is MotionLifecycleSignal.SPEAKING:
        return MotionRequest.speaking_state(True)
    return None
```

The six signals intentionally combine three transient notifications with three
terminal notifications without changing the accepted lifecycle model:

| Hook signal | Canonical source selected for Control B |
|---|---|
| `listening` | `LISTENING_STARTED` |
| `thinking` | `RESPONSE_STARTED` |
| `speaking` | `SYNTHESIS_STARTED` |
| `interrupted` | `TURN_INTERRUPTED` or `TURN_CANCELLED` |
| `completed` | `TURN_COMPLETED` |
| `failed` | `TURN_FAILED` |

Transient notifications have no terminal outcome. Terminal notifications must
match the accepted `TurnOutcome`; cancellation remains distinct in the
notification even though it selects the `interrupted` motion signal.
`TURN_REJECTED` and `SESSION_CLOSED` are not Control A hook signals.

The notification carries the existing session, turn, generation, and source
event sequence. A hook may return one provider-neutral `MotionRequest` or
`None`. An uncorrelated request inherits the notification's turn/generation.
Matching correlation is preserved; partial or mismatched correlation becomes a
public-safe failed hook result and is not executed.

```text
product-specific mapping in Framework core: False
provider-neutral hook return: MotionRequest | None
None result: SKIPPED / not unsupported / not failure
hook exception escapes Framework boundary: False
raw hook exception public: False
conversation terminal changed by hook failure: False
unsupported motion intent channel: MotionOutcome.UNSUPPORTED
```

Unsupported adapter execution remains an existing typed motion outcome. It is
not conflated with a hook skip or hook-resolution failure. The Control B
coordinator must preserve an already committed conversation terminal before it
invokes a terminal hook, and motion/hook failure must not commit or replace a
conversation terminal.

Control A changes no existing runtime source, root-public manifest, public
factory signature, or motion API version. It imports no provider SDK and
performs no provider, network, audio, microphone, or real VTS operation.

```text
exact Control A surface: 5 files
stable explicit package: framework.motion_lifecycle
root-public names: 127 / UNCHANGED
MOTION_API_VERSION: 5.5.0 / UNCHANGED
runtime hook adoption: DEFERRED TO CONTROL B
MotionStage execution: DEFERRED TO CONTROL B
canonical hook/motion event integration: DEFERRED TO CONTROL B
FW-RT6-8b aggregate tasks: 0 / 6 CLOSED
Control B: NOT_AUTHORIZED
FW-RT6-8c motion cancel/clear: NOT_AUTHORIZED
commit / push: NOT_AUTHORIZED
```
<!-- FW-RT6-8b-A-MOTION-LIFECYCLE-HOOK:END -->

<!-- FW-RT6-8b-B-MOTION-LIFECYCLE-ADOPTION:BEGIN -->
## FW-RT6-8b Control B — RealtimeSession motion lifecycle adoption

`RealtimeSession.set_motion_lifecycle_hook(hook)` explicitly installs the one
host/plugin-owned mapping hook for a session. Passing `None` disables it. The
hook is not a factory or `RealtimeSessionConfig` parameter and cannot be
replaced while a turn is active. Product-specific expression, emotion, gesture,
character, model, hotkey, or provider selection remains outside Framework core.

After the canonical source event has been sequenced and delivered, the session
builds one correlated `MotionLifecycleNotification`. The adopted mapping is:

| Canonical source | Hook signal / outcome |
|---|---|
| `LISTENING_STARTED` | `listening` / no outcome |
| `RESPONSE_STARTED` | `thinking` / no outcome |
| `SYNTHESIS_STARTED` | `speaking` / no outcome |
| `TURN_INTERRUPTED` | `interrupted` / `INTERRUPTED` |
| `TURN_CANCELLED` | `interrupted` / `CANCELLED` |
| `TURN_COMPLETED` | `completed` / `COMPLETED` |
| `TURN_FAILED` | `failed` / `FAILED` |

`TURN_REJECTED` and `SESSION_CLOSED` do not invoke the hook. A skipped or failed
hook emits no motion events and starts no stage. Only a mapped
`MotionRequest` enters the existing injected `MotionStage` boundary.

Mapped execution uses the session's existing `RealtimeEventHub`. A usable stage
emits `MOTION_REQUESTED`, `MOTION_STARTED`, then `MOTION_COMPLETED` or
`MOTION_FAILED`. A missing or failed-preflight stage emits requested then one
typed failure without a started event. Stage exceptions, malformed envelopes,
and request/result/context correlation mismatch normalize to a public-safe
failed result; raw error details do not escape. An adapter's existing
`MotionOutcome.UNSUPPORTED` remains unsupported and is not reclassified as hook
skip/failure.

Transient completion admission uses the existing shared
`RealtimeGenerationGate`. A completion retired by interrupt, cancellation,
replacement, or close is dropped with `STALE_RESULT_DROPPED` and a correlated
motion interrupted failure. The motion sidecar never starts or advances a turn
generation.

Terminal motion starts only after the terminal registry commit and canonical
terminal publication. It is a post-terminal side effect validated against that
committed terminal source, not a late pre-terminal completion. It does not
reopen a retired generation, change the conversation state, replace the
conversation outcome, or create a second conversation terminal.

```text
exact Control B surface: 5 files
public registration: RealtimeSession.set_motion_lifecycle_hook / PASS
factory/config hook parameter added: False / PASS
source event published before hook: True / PASS
shared EventSequence owner: RealtimeEventHub / PASS
transient completion freshness owner: RealtimeGenerationGate / PASS
terminal motion reopens generation: False / PASS
conversation terminal changed by hook/stage failure: False / PASS
missing MotionStage: MotionOutcome.NOT_CONFIGURED / PASS
unsupported adapter outcome preserved: MotionOutcome.UNSUPPORTED / PASS
root-public names: 127 / UNCHANGED
REALTIME_API_VERSION: 5.2.0 / UNCHANGED
MOTION_API_VERSION: 5.5.0 / UNCHANGED
FW-RT6-8b aggregate tasks: 0 / 6 CLOSED
Control B status: IMPLEMENTED / AWAITING_REVIEW
FW-RT6-8c motion cancel/clear: NOT_AUTHORIZED
provider/network/audio/microphone/real VTS execution: False / PASS
commit / push: NOT_AUTHORIZED
```
<!-- FW-RT6-8b-B-MOTION-LIFECYCLE-ADOPTION:END -->

<!-- FW-RT6-8c-A-MOTION-CONTROL:BEGIN -->
## FW-RT6-8c Control A — typed motion cancel/stop reach

Control A adds the stable explicit package `framework.motion_control`. It
defines public-safe result facts only; it does not track an active motion,
invoke `MotionStage.cancel`, execute `MotionRequest.stop_motion`, or change
`RealtimeSession.interrupt()` execution.

```python
from framework.motion_control import (
    MotionControlOutcome,
    MotionControlResult,
)
```

`MotionControlOutcome` contains the exact values `REQUESTED`, `COMPLETED`,
`NOT_ACTIVE`, `ALREADY_TERMINAL`, `UNSUPPORTED`, `TIMED_OUT`,
`ALREADY_CLOSED`, and `FAILED`. A result carries existing session, turn,
generation, and request correlation plus separate facts for request cancel,
explicit stop motion, and future-delivery suppression.

```text
request cancel != STOP_MOTION
cancel accepted != cancel completed
provider stop completion inferred from cancel acceptance: False
unsupported stop reports stop_motion_applied: False
```

`InterruptResult.motion_result` is an optional trailing field. Its default is
`None`, so the established nine-field positional prefix and all existing
constructor helpers retain their prior behavior. A supplied result must be a
typed `MotionControlResult`; when both sides identify a turn, their turn IDs
must match.

`RealtimeMotionCapability.stop_motion_supported` is also an optional trailing
field with default `False`. It is independent of the existing
`request_cancel_supported`: a stage may support cooperative cancellation of an
in-flight request without proving that the adapter can execute an explicit
`STOP_MOTION` intent.

Control B may later adopt these facts by tracking active/pending motion,
requesting stage cancellation outside the long-running session operation lock,
installing a one-way late-delivery barrier, and returning motion reach from a
whole-turn interrupt. Control A does none of that runtime work.

The aggregate `InterruptResult.outcome` remains unchanged in Control A and
Control B must not claim that one reached motion stage completes a whole-turn
interrupt. Cross-stage aggregation, partial completion, and final coordinator
outcomes remain FW-RT6-9a work.

```text
exact Control A surface: 7 files
stable explicit package: framework.motion_control
InterruptResult legacy prefix: 9 fields / SAME ORDER
RealtimeMotionCapability legacy prefix: 5 fields / SAME ORDER
aggregate interrupt outcome changed by Control A: False
root-public names: 127 / UNCHANGED
REALTIME_API_VERSION: 5.2.0 / UNCHANGED
MOTION_API_VERSION: 5.5.0 / UNCHANGED
runtime adoption: DEFERRED TO CONTROL B
whole-turn aggregate coordinator: DEFERRED TO FW-RT6-9a
FW-RT6-8c aggregate tasks: 0 / 5 CLOSED
Control B: NOT_AUTHORIZED
provider/network/audio/microphone/real VTS execution: False
commit / push: NOT_AUTHORIZED
```
<!-- FW-RT6-8c-A-MOTION-CONTROL:END -->

<!-- FW-RT6-8c-B-MOTION-CONTROL-ADOPTION:BEGIN -->
## FW-RT6-8c Control B — RealtimeSession motion-control adoption

`RealtimeSession` now owns one internal pending/active lifecycle-motion record.
The record retains the injected `MotionStage`, its correlated
`RealtimeStageContext`, and the mapped `MotionRequest` while `stage.start()` is
in flight. It is not added to the Framework root, session info, factory, config,
or standalone `MotionSession` public surface.

An interrupt reaches motion when its scope is `CURRENT_TURN`, `MOTION`, or
`ALL`, or when `InterruptRequest.stop_motion` is true. Target mismatch never
cancels another turn's motion. No active motion, an already terminal target, and
a closed session return distinct `NOT_ACTIVE`, `ALREADY_TERMINAL`, and
`ALREADY_CLOSED` motion-control outcomes.

The split-phase ordering is deliberate:

```text
snapshot one active motion under the motion-control lock
MotionStage.cancel outside the long session operation lock
optional provider-neutral STOP_MOTION outside that lock
acquire the existing serialized session operation
attach MotionControlResult without changing the aggregate interrupt outcome
```

The accepted construction preflight capability is the sole capability source.
`request_cancel_supported=False` prevents a stage `cancel()` call. An accepted
cancel arms a one-way late-delivery barrier before the interrupt waits for the
session operation lock; when the original `stage.start()` returns, its result is
cleared without a late `MOTION_COMPLETED` or `MOTION_FAILED` publication.
`cancel_completed=True` is reported only after that in-flight call has actually
left.

Request cancellation remains independent of explicit stop motion. A
`STOP_MOTION` request is started only when the cached capability says
`stop_motion_supported=True`. Its result must pass the existing stage/context/
request correlation validation and report `MotionOutcome.COMPLETED` before
`stop_motion_applied=True` is exposed. Unsupported, exceptional, malformed, or
non-completed stop results never claim provider application.

One active work record linearizes concurrent duplicate stage-control requests.
`MotionStage.cancel()` and the explicit stop request each execute at most once
for that work. This is motion-stage duplicate safety only; convergence of whole
interrupt requests and their aggregate terminal results remains FW-RT6-9b.
Session close uses the same pre-lock cooperative-cancel path and retains the
existing one-time stage close ownership.

Control B populates only `InterruptResult.motion_result`. The established
aggregate `InterruptResult.outcome`, provider-cancel and queue-flush fields,
event vocabulary, factory signature, root-public names, and API versions remain
unchanged. LLM/TTS/artifact coordination, partial completion, timeouts, and the
final aggregate outcome remain FW-RT6-9a.

```text
exact Control B surface: 5 files
active/pending motion owner: RealtimeSession / PASS
MotionStage.cancel outside the long session operation lock: PASS
accepted cancel late-delivery barrier: PASS
cancel accepted implies completed: False / PASS
STOP_MOTION capability overclaim: False / PASS
duplicate stage cancel/stop execution: AT_MOST_ONCE / PASS
interrupt motion reach: InterruptResult.motion_result / PASS
aggregate interrupt outcome changed: False
standalone MotionSession public surface changed: False
root-public names: 127 / UNCHANGED
REALTIME_API_VERSION: 5.2.0 / UNCHANGED
MOTION_API_VERSION: 5.5.0 / UNCHANGED
FW-RT6-8c aggregate tasks: 0 / 5 CLOSED
Control B status: IMPLEMENTED / AWAITING_REVIEW
Control C: NOT_AUTHORIZED
FW-RT6-9a: NOT_AUTHORIZED
provider/network/audio/microphone/real VTS execution: False
commit / push: NOT_AUTHORIZED
```
<!-- FW-RT6-8c-B-MOTION-CONTROL-ADOPTION:END -->

<!-- FW-RT6-9a-A-INTERRUPT-COORDINATION:BEGIN -->
## FW-RT6-9a Control A — interrupt coordination result contract

Control A adds the explicit-only `framework.interrupt_coordination` package.
It defines provider-neutral subsystem reach and aggregate result facts; it does
not register active stages, call a stage cancel method, invalidate an artifact,
wait for cancellation, or change `RealtimeSession.interrupt()` execution.

```python
from framework.interrupt_coordination import (
    InterruptAggregateOutcome,
    InterruptAggregateResult,
    InterruptSubsystem,
    InterruptSubsystemOutcome,
    InterruptSubsystemResult,
)
```

One result identifies exactly one of `TEXT_GENERATION`, `TTS_GENERATION`,
`TTS_QUEUE`, `AUDIO_ARTIFACT`, or `MOTION`. Its typed facts keep Framework
cooperative cancellation, provider hard cancellation, future-delivery
suppression, and affected item counts independent.

```text
cooperative cancel != provider hard cancel
cancel accepted != cancel completed
provider hard cancel applied requires advertised support: True
unsupported overclaim: False
```

`InterruptAggregateResult.from_results(...)` derives the aggregate outcome
from a non-empty, unique, session/turn-correlated set of subsystem results.
Uniform subsystem outcomes map to the corresponding aggregate; heterogeneous
outcomes map to `PARTIAL`. A caller cannot label unsupported or mixed results
as completed.

`InterruptRequest.timeout_seconds` is an optional trailing field. `None`
preserves existing behavior; supplied values must be finite and greater than
zero. Control A only validates and carries the value. It starts no timer.

`InterruptResult` accepts one optional trailing `coordination_result`
constructor projection. The established ten dataclass fields through
`motion_result`, existing helper constructors, aggregate `InterruptOutcome`,
and default behavior remain unchanged. A supplied aggregate must be typed and
must match the interrupt turn when both identify one.

Control B may later add the internal active-stage registry and compose existing
text generation, TTS generation/queue, artifact invalidation, and motion
control primitives. Whole-request duplicate convergence and race ordering
remain FW-RT6-9b; barge-in decision/execution remains FW-RT6-9c.

```text
exact Control A surface: 6 files
stable explicit package: framework.interrupt_coordination
subsystem reach observable: MODEL READY
aggregate outcome derived from subsystem results: True
partial result: PASS
unsupported overclaim: False
InterruptRequest legacy prefix: 8 fields / SAME ORDER
InterruptResult accepted dataclass fields: UNCHANGED
root-public names: 127 / UNCHANGED
REALTIME_API_VERSION: 5.2.0 / UNCHANGED
MOTION_API_VERSION: 5.5.0 / UNCHANGED
runtime adoption: DEFERRED TO CONTROL B
duplicate/race ordering: DEFERRED TO FW-RT6-9b
barge-in execution: DEFERRED TO FW-RT6-9c
FW-RT6-9a aggregate tasks: 0 / 9 CLOSED
Control B: NOT_AUTHORIZED
provider/network/audio/microphone/real VTS execution: False
commit / push: NOT_AUTHORIZED
```
<!-- FW-RT6-9a-A-INTERRUPT-COORDINATION:END -->


<!-- FW-RT6-9a-B-INTERRUPT-COORDINATION-ADOPTION:BEGIN -->
## FW-RT6-9a Control B — interrupt coordination runtime adoption

`RealtimeSession` now owns a private active-stage registry for the
provider-neutral text-generation and voice-output execution boundaries. The
registry retains only the stage object plus public-safe session, turn, and
generation correlation. It does not expose provider request objects, response
text, audio bytes, artifact paths, credentials, or provider clients.

The internal `_execute_interruptible_stage(...)` boundary installs exactly one
owner for `text_generation` or `tts_generation`, executes the injected stage,
then clears the owner and signals completion. Once cooperative cancellation is
accepted, a one-way late-delivery barrier suppresses the eventual stage
envelope even when provider work returns later.

`RealtimeSession.interrupt(...)` and `cancel_current_turn(...)` expand the
accepted request scope and additive flags into a stable order:

```text
TEXT_GENERATION -> TTS_GENERATION -> TTS_QUEUE -> AUDIO_ARTIFACT -> MOTION
```

Active text/TTS cancellation and motion control are dispatched outside the
long session operation lock. The short registry locks are not held while a
stage method executes. Text and boolean-returning TTS stages use a bounded
completion wait; an explicit positive `timeout_seconds` supplies the request
budget, while `None` applies an internal 0.25 second safety bound without
changing the public request projection.

Voice-output reach remains capability-gated and fact-separated:

```text
generation_cancel_supported -> VoiceOutputStage.cancel(context=...)
pending_flush_supported -> clear_pending(context=...)
active_audio_invalidation_supported -> invalidate_completed(context)
provider_hard_cancel_supported != provider_hard_cancel_applied
```

Missing stages and unsupported capabilities never trigger control calls.
Malformed results and stage exceptions map to typed `FAILED`; accepted but
incomplete cooperative cancellation maps to `TIMED_OUT`; configured idle work,
terminal turns, unknown targets, and closed sessions remain distinct. Pending
clear counts and artifact invalidation counts are reported independently.

The accepted FW-RT6-8c `MotionControlResult` remains the single motion-control
source and is projected into the `MOTION` subsystem result. The five typed
results are then passed to `InterruptAggregateResult.from_results(...)`, so a
mixed runtime observation derives `PARTIAL` and cannot be relabeled completed.
The additive aggregate is exposed through `InterruptResult.coordination_result`.
The established outer `InterruptOutcome` maps accepted/effective work to
`ACCEPTED`, bounded failure/timeout to `FAILED`, and preserves legacy idle,
explicit-unknown, terminal, and closed behavior where no effect occurred.

Accepted runtime coordination emits `INTERRUPT_REQUESTED`,
`INTERRUPT_ACCEPTED`, and, for a terminal aggregate,
`INTERRUPT_COMPLETED`, before committing the current turn's existing
`TURN_INTERRUPTED` terminal boundary. Existing first-terminal and generation
freshness gates remain authoritative.

Control B does not add a root-public symbol, constructor/factory parameter, or
version bump. It does not implement whole-request duplicate convergence,
interrupt/completion/close race ordering, or new-turn-during-interrupt rules;
those remain FW-RT6-9b. It also does not execute barge-in decisions; that
remains FW-RT6-9c.

```text
exact Control B surface: 5 files
active-stage registry: RealtimeSession PRIVATE
stage control outside the long session operation lock: True
bounded completion wait: True
late-delivery barrier: True
runtime subsystem reach observable: True
runtime partial result: PASS
unsupported overclaim: False
root-public names: 127 / UNCHANGED
REALTIME_API_VERSION: 5.2.0 / UNCHANGED
MOTION_API_VERSION: 5.5.0 / UNCHANGED
FW-RT6-9a aggregate tasks: 0 / 9 CLOSED
Control C: NOT_AUTHORIZED
FW-RT6-9b: NOT_AUTHORIZED
FW-RT6-9c: NOT_AUTHORIZED
provider/network/audio/microphone/real VTS execution: False
commit / push: NOT_AUTHORIZED
```
<!-- FW-RT6-9a-B-INTERRUPT-COORDINATION-ADOPTION:END -->


<!-- FW-RT6-9b-A-INTERRUPT-ORDERING:BEGIN -->
## FW-RT6-9b Control A — duplicate interrupt and race ordering contract

Control A fixes the provider-neutral ordering policy in the explicit-only
`framework.interrupt_ordering` package. It adds models and validation only;
`RealtimeSession` does not import the package yet and no runtime lock, owner,
wait, terminal reservation, flush, close, or turn-admission behavior changes.

```python
from framework.interrupt_ordering import (
    DEFAULT_INTERRUPT_ORDERING_POLICY,
    InterruptAdmissionOutcome,
    InterruptOrderingDecision,
    InterruptOrderingKey,
)
```

The accepted request identity decision is deliberately small:

```text
public interrupt request ID introduced: False
idempotency key: (session_id, resolved_turn_id)
```

One resolved turn already has exactly one Framework terminal boundary. A
second public request ID would allow callers to describe multiple independent
interrupt operations for the same terminal turn and would weaken whole-turn
idempotency. An interrupt without an explicit `turn_id` must therefore resolve
the current turn once at admission; that resolved identity, together with the
session identity, is the stable key for the entire operation.

Control B must adopt the following order without reinterpretation:

1. The first interrupt admission for a key becomes the sole owner and reserves
   that turn's interrupt terminal before any long-running subsystem control.
2. A concurrent or later duplicate waits for and reuses the owner's exact
   terminal `InterruptResult`. It emits no second interrupt/turn-terminal event
   and does not repeat cancel, queue, artifact, motion, or flush effects.
3. Normal completion versus interrupt is decided by the first terminal
   reservation. A pre-existing normal terminal wins without interrupt effects;
   an interrupt reservation suppresses a later normal terminal publication.
4. Close versus interrupt is decided by first admission. Close admitted first
   yields the existing closed result; an interrupt owner admitted first
   finalizes its result before close finishes.
5. A flush requested by the interrupt owner executes once before that owner's
   terminal result. A standalone flush admitted during interrupting is
   serialized after the owner and cannot repeat the owner's flush.
6. A new turn requested while an interrupt owner is active returns the existing
   typed rejected turn result with public-safe reason `interrupt_in_progress`;
   it does not block and cannot become the active turn implicitly.

`InterruptOrderingDecision` reports only admission facts. `OWNER` is the sole
decision allowed to execute interrupt work and reserve the terminal;
`DUPLICATE_REPLAY` is required to reuse the owner result without side effects.
Existing-terminal, closed, and new-turn-rejected decisions cannot claim
execution. These models do not claim that Control B runtime adoption already
exists.

The accepted root `InterruptRequest` and `InterruptResult` field inventories,
factory signature, root-public exports, event vocabulary, and API versions stay
unchanged. Deterministic fake runtime race execution remains Control B work, so
none of the seven aggregate tasklist checkboxes close in Control A. Barge-in
decision/execution remains FW-RT6-9c.

```text
exact Control A surface: 5 files
stable explicit package: framework.interrupt_ordering
public interrupt request ID introduced: False
idempotency key: (session_id, resolved_turn_id)
duplicate result: REPLAY OWNER TERMINAL RESULT
normal completion race: FIRST TERMINAL RESERVATION WINS
close race: FIRST ADMISSION WINS
flush race: OWNER FLUSH BEFORE TERMINAL
new turn during interrupt: TYPED REJECT
multiple turn terminal events: False
root-public names: 127 / UNCHANGED
REALTIME_API_VERSION: 5.2.0 / UNCHANGED
MOTION_API_VERSION: 5.5.0 / UNCHANGED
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
## FW-RT6-9b Control B — whole-request interrupt ordering adoption

Control B adopts the accepted Control A ordering rules inside
`RealtimeSession` without adding a public request ID or changing the existing
interrupt request/result fields. The session owns one private registry keyed
by the accepted `(session_id, resolved_turn_id)` identity. Admission resolves
an omitted turn once, and the first matching active-turn request is the only
owner allowed to reach cancellation, queue, artifact, motion, flush, or
interrupt-event effects.

A concurrent duplicate waits outside the long session operation lock. A later
duplicate with the same resolved turn key also reuses the retained owner entry.
Both return the exact owner `InterruptResult` object and neither emits another
interrupt event or repeats a subsystem effect. `interrupt(...)` and
`cancel_current_turn(...)` share this same private admission path.

The owner prepares that immutable terminal `InterruptResult` before any
synchronous Framework interrupt callback is delivered. A same-owner reentrant
`interrupt(...)` or `cancel_current_turn(...)` from such a callback therefore
replays the exact prepared object immediately instead of waiting on its own
completion event. This preserves callback reentrancy without a self-deadlock or
an additional interrupt effect.

The owner reserves the turn terminal atomically with its registry admission.
The central terminal commit path consults that reservation, so a normal
completion admitted first remains authoritative, while a later normal terminal
publication pauses outside the session lock until the interrupt owner resolves.
An accepted owner publishes the single `TURN_INTERRUPTED` terminal and
suppresses the deferred normal terminal. If the aggregate interrupt is not
accepted, the reservation is released and any already prepared normal terminal
is published instead; unsupported control therefore does not overclaim an
interruption.

Close uses the same first-admission boundary. A close admitted first keeps the
existing closed result and blocks later interrupt effects. If the interrupt
owner was admitted first, close waits without holding the session operation
lock and completes only after the owner result is finalized. A reentrant close
from the owner thread is deferred until owner completion, avoiding callback
deadlock.

When `InterruptRequest.flush_output` is true, the sole owner executes one typed
output flush before its turn terminal. A standalone `flush_output(...)`
admitted while that owner is active waits outside the operation lock and reuses
the owner's flush result for the same turn, so it cannot repeat the owner effect.
The owner likewise prepares its typed flush result before the synchronous
`OUTPUT_FLUSH_REQUESTED` callback. A same-owner reentrant `flush_output(...)`
for that turn returns the prepared result and cannot recursively execute or emit
a second flush.
A genuinely new turn admitted during active interrupt work is rejected
immediately with the existing typed `RealtimeTurnStartResult` / rejected
`RealtimeTurnResult` and public-safe reason `interrupt_in_progress`. Repeating
the already active turn identity remains an idempotent start and allocates no
new work.

The explicit `framework.interrupt_ordering` model package remains absent from
the Framework root and is not eagerly imported. Runtime composition mirrors
its accepted rules with private session state so the accepted Control A lazy
root-import gate remains valid. Factory parameters, root-public names, event
types, realtime/motion API versions, and provider/network boundaries are
unchanged. Deterministic provider-free tests cover owner/duplicate replay,
normal-terminal and close races, owner/standalone flush ordering, typed new-turn
rejection, the shared cancel/interrupt owner, same-owner interrupt callback
replay, and same-owner flush callback reuse.

```text
exact Control B surface: 5 files
private owner registry: RealtimeSession / PASS
idempotency key: (session_id, resolved_turn_id) / PASS
duplicate wait outside operation lock: True / PASS
duplicate exact InterruptResult identity: True / PASS
repeat subsystem/flush/event effects: False / PASS
reentrant interrupt callback: REENTRANT CALLBACK REPLAY / EXACT OWNER RESULT / PASS
reentrant interrupt callback deadlock: False / PASS
normal completion race: FIRST TERMINAL RESERVATION WINS / PASS
unsupported interrupt overclaims turn terminal: False / PASS
close race: FIRST ADMISSION WINS / PASS
owner flush before terminal: True / PASS
standalone flush repeats owner effect: False / PASS
reentrant owner flush: REENTRANT OWNER FLUSH REUSE / SINGLE EFFECT / PASS
new turn during interrupt: interrupt_in_progress typed reject / PASS
root-public names: 127 / UNCHANGED
REALTIME_API_VERSION: 5.2.0 / UNCHANGED
MOTION_API_VERSION: 5.5.0 / UNCHANGED
focused Control B tests: 11 / PASS
FW-RT6-9b aggregate tasks: 0 / 7 CLOSED
Control C: NOT_AUTHORIZED
FW-RT6-9c: NOT_AUTHORIZED
provider/network/audio/microphone/real VTS execution: False
commit / push: NOT_AUTHORIZED
```
<!-- FW-RT6-9b-B-INTERRUPT-ORDERING-ADOPTION:END -->


<!-- FW-RT6-9c-A-BARGE-IN-CONTROL:BEGIN -->
## FW-RT6-9c Control A — barge-in decision-to-control-plan contract

Control A introduces the explicit provider-neutral
`framework.barge_in_control` package. It does not change the accepted root
public facade. `BargeInControlPlan` and `build_barge_in_control_plan(...)` are
available only through that explicit package, keeping `import framework` lazy
and the accepted 127-name root surface unchanged.

`decide_barge_in(...)` remains a policy decision boundary. Neither an existing
`BargeInDecision` nor the new plan builder executes an interrupt, flushes a
queue, stops motion, invokes a provider, or acquires microphone input. The host
application remains the owner of speech/activity detection and explicitly
supplies the resulting decision to later execution code.

The pure plan builder combines one immutable `BargeInDecision` with one
immutable `RealtimeCapabilitySnapshot`. It keeps requested, supported, and
planned facts separate. A rejected/disabled decision produces no coordinator
request. A supported `flush_output` decision produces a queue-scoped request;
an unsupported flush produces an effectively disabled, non-executing plan.

A requested `hard_cancel` or `turn_takeover` remains visible as intent. When
`hard_cancel_supported` is false, the effective mode is truthfully downgraded
to `soft_interrupt` and the plan cannot claim provider hard-cancel execution.
Supported queue flush may remain in that weaker plan, while unsupported queue
flush is omitted and recorded in `capability_downgraded`. The generated
`coordinator_request` contains only effects admitted by the capability
snapshot and retains the existing `user_barge_in` reason and turn identity.

Control A adds models and validation only. It does not modify
`RealtimeSession`, add `execute_barge_in(...)`, submit a request to the
interrupt coordinator, or publish runtime results. Control B may adopt the
plan by delegating its exact `coordinator_request` to the accepted
whole-request interrupt owner/coordinator. It must not bypass that owner or
re-interpret unsupported capability claims. Therefore none of the five
FW-RT6-9c aggregate task checkboxes close in Control A.

```text
exact Control A surface: 5 files
stable explicit package: framework.barge_in_control
barge-in policy triggers microphone: False
decision != execution: True
control plan side-effect-free: True
rejected decision executes: False
unsupported flush execution: False
unsupported hard cancel effective mode: soft_interrupt
capability downgrade truthful: True
root-public names: 127 / UNCHANGED
REALTIME_API_VERSION: 5.2.0 / UNCHANGED
MOTION_API_VERSION: 5.5.0 / UNCHANGED
runtime adoption: DEFERRED TO CONTROL B
FW-RT6-9c aggregate tasks: 0 / 5 CLOSED
Control B: NOT_AUTHORIZED
FW-RT6-9d: NOT_AUTHORIZED
provider/network/audio/microphone/real VTS execution: False
commit / push: NOT_AUTHORIZED
```
<!-- FW-RT6-9c-A-BARGE-IN-CONTROL:END -->


<!-- FW-RT6-9c-B-BARGE-IN-EXECUTION:BEGIN -->
## FW-RT6-9c Control B — barge-in plan execution adoption

Control B adds one provider-neutral session method:

```python
result = session.execute_barge_in(plan)
```

The caller still owns microphone, speech-activity, and barge-in detection. It
first obtains a pure `BargeInDecision`, builds a `BargeInControlPlan` against
the session's immutable `capabilities`, and then explicitly supplies that plan
for execution. `decide_barge_in(...)` does not call `execute_barge_in(...)` and
does not execute an interrupt.

`execute_barge_in(...)` accepts only a validated `BargeInControlPlan`. The hard
cancel and queue-flush capability facts stored in that plan must match the
executing session. A mismatch is rejected rather than reinterpreted or silently
downgraded against a different runtime snapshot.

An executing plan delegates the exact same `plan.coordinator_request` object to
the accepted ordered interrupt owner. The method adds no second coordinator,
terminal owner, flush owner, event sequencer, or duplicate registry. Therefore
concurrent and later execution of the same turn plan inherits the accepted
single-owner behavior and replays the same `InterruptResult` without repeating
stage cancellation, flush, interrupt events, or the turn terminal event.

A rejected, disabled, or unsupported flush-only plan carries no coordinator
request. Execution returns a typed `InterruptOutcome.UNSUPPORTED` result and
emits no interrupt or flush effect. A closed session returns the accepted
`ALREADY_CLOSED` result. Hard-cancel and turn-takeover intent without advertised
provider support remains the Control A `soft_interrupt` downgrade; only its
supported request reaches the coordinator.

Control B introduces no event type. For an executing accepted plan, existing
barge-in decision events precede the existing interrupt requested/accepted/
completed events and the single turn terminal. Non-executing plans add no
interrupt event. Root exports, factory parameters, `InterruptRequest` and
`InterruptResult` fields, and API versions stay unchanged.

The implementation also repairs the historical `BargeInPolicy.flush_output`
field/factory name collision. `BargeInPolicy.flush_output()` remains the
accepted factory, while every instance now retains a real boolean
`flush_output` field and the default, disabled, and soft policies are truthfully
`False`.

```text
exact Control B surface: 7 files
RealtimeSession.execute_barge_in(plan): ADOPTED
decision automatically executes: False
decision != execution: True
plan capability/session mismatch: TYPED REJECT
exact coordinator request delegation: True
second interrupt owner introduced: False
non-executing plan interrupt effects: False
unsupported flush execution: False
duplicate result: EXACT OWNER InterruptResult OBJECT
barge-in event order: DECISION BEFORE INTERRUPT BEFORE TERMINAL
microphone detection in core: False
hard-cancel downgrade: soft_interrupt
BargeInPolicy flush field/factory collision: FIXED / COMPATIBLE
root-public names: 127 / UNCHANGED
REALTIME_API_VERSION: 5.2.0 / UNCHANGED
MOTION_API_VERSION: 5.5.0 / UNCHANGED
provider/network/audio/microphone/real VTS execution: False
FW-RT6-9c aggregate tasks: 0 / 5 CLOSED
Control B status: IMPLEMENTED / AWAITING_REVIEW
Control C: NOT_AUTHORIZED
FW-RT6-9d: NOT_AUTHORIZED
commit / push: NOT_AUTHORIZED
```
<!-- FW-RT6-9c-B-BARGE-IN-EXECUTION:END -->


<!-- FW-RT6-9d-A-ATOMIC-DELIVERY-INGRESS:BEGIN -->
## FW-RT6-9d Control A — atomic stale-delivery application boundary

FW-RT6-9d reuses the existing session-owned generation gate. Control A adds no
new public host call and no second stale-result owner. Its internal contract is:

```python
decision = generation_gate.apply_completion(
    completion_envelope,
    deliver=apply_current_value,
)
```

The generation check and the bounded internal application callback share one
gate lock section. A current generation can apply its value once. An old
callback retired by a new turn, interrupt, cancel, close, reset, or terminal
cannot call the application callback. Unknown and turn-mismatched generations
are also rejected before application.

The four later runtime delivery sites use these canonical stage labels:

```text
text_generation_delta
voice_input_transcript
voice_output_artifact
motion_completion
```

Control A retains the existing diagnostic contract. `stale_completion_count`
records every rejected admission and the returned typed decision retains
`retired_generation`, `unknown_generation`, or `turn_mismatch`, plus the stable
retirement reason where applicable. No existing diagnostics mapping key,
public event, callback shape, result model, root export, factory parameter, or
API version changes.

The `deliver` callback is Framework-internal and bounded. Host callbacks,
provider requests, network calls, microphone access, playback, and real motion
must execute outside this lock-held boundary. Callback exceptions propagate
without retry and do not become false stale observations.

Control A does not yet wire the four stage owners. Text delta, transcript, TTS
artifact, and motion completion adoption is the separately reviewed Control B
surface. Host applications require no migration for Control A.

```text
checkpoint: FW-RT6-9d Control A
baseline head: 9bb6571d3c29a2c5be444cc1b6a49a3ef94225ef
exact Control A surface: 5 files
existing freshness owner reused: True
atomic generation check before bounded delivery: PASS
old callback application after new turn/interrupt/cancel/close/reset: False
stale count/drop reason retained: PASS
generation diagnostics keys changed: False
public host migration required: False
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
## FW-RT6-9d Control B — stale output cannot cross the host boundary

Control B connects the accepted atomic generation check to the Framework
owners that can hand text, transcript, audio, or motion completion to app code.
Host applications do not add a second generation registry and do not compare
generation IDs themselves.

```text
text delta: checked before stream delta state/return
final transcript: checked after listening completion and before final event
TTS artifact: checked before stage audio handoff publication
motion completion: checked before completed state/event publication
```

For cancel-aware text streaming, the provider-neutral stream accepts an
optional Framework `generation_gate` composition argument. Framework
composition supplies the same common gate when the stream participates in a
session-owned generation. Existing standalone, gate-less construction remains
compatible. A rejected delta is not returned, does not increment the delivered
count, and cannot enter completed conversation history.

Voice input keeps microphone and provider execution outside the gate. Only the
bounded final-result application is guarded. An abort, new input, or session
close that retires the generation first prevents `TRANSCRIPT_FINAL`; the app
receives the established interrupted result and typed stale diagnostic.

Voice synthesis keeps provider execution and host playback outside the gate.
The accepted bounded callback associates an opaque FW artifact with the current
generation. A stale result exposes neither an artifact reference nor an audio
URL. Any provider-created FW artifact is invalidated during suppression.

Motion keeps the existing motion/event owners. Atomic result application wins
before a competing generation advance or is rejected as stale; rejected work
cannot publish `MOTION_COMPLETED`. Existing motion interrupted results and
diagnostics are preserved.

The four internal stage labels are exactly:

```text
text_generation_delta
voice_input_transcript
voice_output_artifact
motion_completion
```

No new event type, public result field, root import, factory parameter, or API
version is introduced. Existing count-only generation diagnostics remain
unchanged and returned typed decisions preserve the exact stale/drop reason.
Control B adds no reset/recovery method and does not authorize FW-RT6-10a.

```text
checkpoint: FW-RT6-9d Control B
baseline head: d01476a02586940dc7950ae18f7c8f2e96f706fe
exact Control B surface: 10 files
four runtime delivery owners adopted: PASS
generation owner reused: True
late text/transcript/artifact/motion delivery: False / PASS
focused Control B tests: 14 / PASS
full Framework unit suite: 493 / PASS
public host migration required: False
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
<!-- FW-RT6-9d-B-RUNTIME-ADOPTION:END -->


<!-- FW-RT6-10a-A-RECOVERY-CONTROL:BEGIN -->
## FW-RT6-10a Control A — host recovery/reset planning boundary

Hosts continue to consume the existing `RealtimeTurnResult.recovery_action`.
Control A adds an explicit provider-neutral planning package:

```python
from framework.recovery_control import build_recovery_control_plan

plan = build_recovery_control_plan(result.recovery_action)
```

Planning does not execute recovery. `none` and `reuse_session` require no
reset. `reset_turn` selects the explicit `turn_only` scope; `reset_session`
selects `session`. Both reset plans truthfully require a generation advance,
but Control A does not yet perform it.

A turn-only reset loses the active-turn provider context and any in-flight
stage context. A session reset additionally loses provider conversation and
provider session context. Applications must not assume that provider memory,
conversation history, connection affinity, or pending provider work survives
a session reset.

`reconnect`, `close_session`, and `permanent_failure` are not reset aliases.
Their plans require reconnect, close, or permanent-failure handling
respectively. A permanent failure also requires close and is never retryable by
inventing a reset.

The typed `RecoveryResetResult` contract distinguishes applied, not-required,
reconnect-required, close-required, permanently-failed, and failed outcomes.
Applied resets require distinct old/new generation IDs. Reset failure uses one
public-safe `RecoveryResetErrorCode`; it does not publish raw provider errors
or claim that generation advance succeeded.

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
public host reset call: NOT_AVAILABLE IN CONTROL A
framework root-public names: 127 / UNCHANGED
REALTIME_API_VERSION: 5.2.0 / UNCHANGED
MOTION_API_VERSION: 5.5.0 / UNCHANGED
provider/network/audio/microphone/real VTS execution: False
FW-RT6-10a aggregate tasks: 0 / 7 CLOSED
Control B implementation: NOT_AUTHORIZED
FW-RT6-10b implementation: NOT_AUTHORIZED
commit / push: NOT_AUTHORIZED
```

Applications require no migration in Control A. Runtime execution remains an
explicit later host/session call after separately reviewed Control B adoption.
<!-- FW-RT6-10a-A-RECOVERY-CONTROL:END -->


<!-- FW-RT6-10a-B-RECOVERY-EXECUTION:BEGIN -->
## FW-RT6-10a Control B — session-owned recovery/reset execution

Control B adopts the accepted immutable plan through one explicit host call:

```python
plan = build_recovery_control_plan(turn_result.recovery_action)
reset_result = session.reset(plan)
```

The exact `plan` object is retained by the typed `RecoveryResetResult`.
Planning still performs no effects. `none` and `reuse_session` return
`not_required`; reconnect, close, and permanent-failure plans retain their
typed non-reset outcomes without advancing a generation or executing their
later lifecycle actions.

Executing reset plans reuse the session-owned `RealtimeGenerationGate`; no
second recovery or freshness owner is introduced. The gate retires an active
generation with the stable `reset` reason and allocates exactly one distinct
replacement. A non-terminal active turn is rebound to that replacement. If
the previous turn is already terminal, the replacement remains pending and
is consumed exactly by the next explicitly admitted turn. A terminal turn ID
is never reopened.

The reset and atomic completion-application boundaries share the existing
reentrant session operation lock. Whichever operation wins completes first:

```text
completion wins:
current value applied once, then reset advances generation

reset wins:
old completion rejected, deliver callback not called
```

Both `turn_only` and `session` remain explicit result scopes. Framework-owned
active-turn, in-flight, conversation, and provider-session context named by
the plan must be treated as lost across the reset boundary. Control B performs
no provider/network reset call and retains no raw provider exception. A
colliding interrupt, motion, or stage-control owner returns retryable
`active_operation`; a closed session or missing prior generation returns a
public-safe typed failure without claiming generation advance.

Reset emits no new event. It changes no event vocabulary, root export,
`RealtimeSessionInfo` field, factory parameter, or API version. Provider,
network, audio, microphone, playback, and real VTube Studio execution remain
outside this boundary.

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


<!-- FW-RT6-10b-A-SESSION-CLOSE:BEGIN -->
## FW-RT6-10b Control A — public-session close/dispose planning boundary

All public sessions retain their existing `close()`, `dispose()`, context
manager, and typed post-close operation behavior in Control A. The checkpoint
adds one explicit provider-neutral package for the facts and results that a
later session-owned close must record:

```python
from framework.session_close import build_session_close_plan

plan = build_session_close_plan(
    active_turn_terminal_required=True,
    stage_cleanup_required=True,
    callback_hub_close_required=True,
    execution_bridge_shutdown_required=True,
)
```

Planning is not execution. The public session remains the close owner; the
plan does not invoke a provider, stage, callback, bridge, thread, event, or
generation transition. Text, voice-input, voice-output, realtime, and motion
session adoption is separately reviewed Control B work.

The canonical cleanup targets are `active_turn`, `stage`, `provider_client`,
`callback_hub`, and `execution_bridge`. Each target records exactly one typed
outcome: `not_required`, `completed`, `already_closed`, `timed_out`, or
`failed`. A repeated session close is the aggregate `already_closed` outcome
and attempts no target again.

An active realtime turn must ultimately enter the existing terminal registry
with `TurnOutcome.CLOSED`. It must not be abandoned by merely clearing the
active context. The final close path emits one `SESSION_CLOSED` event in total;
when a turn is active, that one event also carries its closed terminal context.
The callback hub is sealed and callback references are removed only after the
final close event delivery completes.

Stage, provider/client, and execution-bridge cleanup have finite positive
deadlines in the immutable plan. Control B must report a deadline overrun as
`timed_out`, verify bridge stop before claiming completion, and never convert
a raw cleanup exception into public metadata. Cleanup failure or timeout can
produce `closed_with_cleanup_failures`, but cannot reopen the session or
permit another cleanup attempt through duplicate `close()`.

`SessionCloseResult.diagnostics` is count-only. It reports required,
attempted, completed, timed-out, failed, and active-turn-terminalized counts.
It contains no credential, provider payload, transcript, audio, private path,
raw exception, implementation object, callback, thread, or client identity.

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

Applications require no migration in Control A. Existing session methods and
return types remain unchanged until the session-by-session adoption contract
is reviewed and explicitly authorized.
<!-- FW-RT6-10b-A-SESSION-CLOSE:END -->


<!-- FW-RT6-10b-B-SESSION-CLOSE:BEGIN -->
## FW-RT6-10b Control B — unified close/dispose integration behavior

Host applications keep using the existing lifecycle methods:

```python
session.close()                 # returns None
result = session.last_close_result
session.dispose()               # idempotent compatibility alias
```

The five public session types expose `last_close_result` without adding a root
export or changing a factory signature. It is `None` until close completes,
contains the immutable first-close `SessionCloseResult`, and becomes the typed
`already_closed` result after a repeated close request. Repeated requests do not
run cleanup or emit a second final close event.

For realtime sessions, an admitted active turn becomes the existing typed
`TurnOutcome.CLOSED` terminal record. The one final `SESSION_CLOSED` event
carries that turn and generation when present. It is delivered before the
Framework callback hub is sealed. Injected stage closes share one deadline and
run concurrently; bridge cleanup is successful only when the worker has
actually stopped. A timeout or cleanup error is observable through count-only
diagnostics while `is_closed` remains true.

Text-chat and voice-input active work stops delivering application payloads
after close. Their close event retains the current turn/generation context.
Previously accepted compatibility behavior remains intact for an idle
text-chat post-close interrupt result and for one voice-input stale-drop
diagnostic that retires an in-flight provider completion. Those compatibility
diagnostics do not reopen the session or deliver the stale transcript.

Voice output has no persistent provider client, so close performs no provider
call. Motion closes its persistent VTube Studio composition when one exists,
maps the typed transport result, verifies that the bridge is no longer alive,
and releases public callbacks and shared realtime subscriptions.

Bounded cleanup of an arbitrary synchronous injected stage uses a daemon
isolation worker. Python cannot forcibly stop external synchronous code, but a
deadline overrun returns promptly and the late worker cannot mutate the
published session result, final event, or callback collections.

```text
checkpoint: FW-RT6-10b Control B
baseline head: 6153661b3960fbfa1130b2caef39e48717ad8e80
exact Control B surface: 11 files
public session types adopted: 5 / 5
close/dispose/context-manager signatures: UNCHANGED
last close result property: last_close_result / READ-ONLY
active turn close outcome: TurnOutcome.CLOSED / TYPED
cleanup targets: 5 / TYPED
stage cleanup common deadline: ENFORCED
provider cleanup timeout: ENFORCED WHEN PERSISTENT
execution bridge stop: VERIFIED BEFORE COMPLETED
callback cleanup: AFTER FINAL DELIVERY
cleanup failure reopens session: False
duplicate close re-runs cleanup: False
post-close operation results: EXISTING TYPED CONTRACT / RETAINED
root import loads framework.session_close eagerly: False
framework root-public names: 127 / UNCHANGED
REALTIME_API_VERSION: 5.2.0 / UNCHANGED
MOTION_API_VERSION: 5.5.0 / UNCHANGED
existing tests changed: False
docs/v600_tasklist.md changed: False
FW-RT6-10b aggregate tasks: 0 / 7 CLOSED
Control B implementation: IMPLEMENTED / AWAITING_REVIEW
Control B commit / push: NOT_AUTHORIZED
Control C: NOT_AUTHORIZED
```

No application migration is required. This candidate authorizes neither
aggregate closure nor publishing.
<!-- FW-RT6-10b-B-SESSION-CLOSE:END -->


<!-- FW-RT6-10c-A-PUBLIC-DIAGNOSTICS:BEGIN -->
## FW-RT6-10c Control A — public diagnostics model boundary

Control A adds immutable, provider-neutral diagnostics vocabulary without
changing an application-facing session method or factory signature. The new
types are intentionally explicit-package-only:

```python
from framework.session_diagnostics import (
    SessionDiagnosticsSnapshot,
    SessionTerminalSnapshot,
    build_session_diagnostics_snapshot,
    build_session_terminal_snapshot,
)
```

Applications do not migrate in Control A. In particular,
`RealtimeSession.diagnostics_snapshot` does not exist yet; coherent capture
under the existing serialized session operation boundary is reserved for
Control B.

The future operator view is constrained to current public state/phase, paired
active turn and generation IDs, queue depth, active-generation count, a
redacted terminal summary, derived public error code, and three integer
counters for stale completion, duplicate terminal, and event-history overflow.
It does not expose a provider response, transcript, prompt, output text, audio,
artifact, metadata, exception, credential, safe message, filesystem path,
callback, thread, client, or private object identity.

`as_dict()` emits only JSON-friendly public primitives. A closed snapshot has
no active context, active generation count is zero or one, and all counters are
non-negative integers that reject boolean values.

```text
checkpoint: FW-RT6-10c Control A
baseline head: 3fe21fd1aec9f38019e1bfadb946f3246edc7799
exact implementation surface: 5 files
runtime adoption: DEFERRED_TO_CONTROL_B
root diagnostics exports: 0 / UNCHANGED
framework root-public names: 127 / UNCHANGED
REALTIME_API_VERSION: 5.2.0 / UNCHANGED
MOTION_API_VERSION: 5.5.0 / UNCHANGED
provider execution: False
docs/v600_tasklist.md changed: False
FW-RT6-10c aggregate tasks: 0 / 9 CLOSED
Control B: NOT_AUTHORIZED
Control C: NOT_AUTHORIZED
commit / push: NOT_AUTHORIZED
```

Control A is a model and privacy-projection contract only.
<!-- FW-RT6-10c-A-PUBLIC-DIAGNOSTICS:END -->


<!-- FW-RT6-10c-B-PUBLIC-DIAGNOSTICS:BEGIN -->
## FW-RT6-10c Control B — application diagnostics observation

Applications can read current public operator state without invoking a
provider or receiving a private-rich runtime object:

```python
snapshot = session.diagnostics_snapshot

print(snapshot.state.value)
print(snapshot.phase.value if snapshot.phase is not None else None)
print(snapshot.queue_depth)
print(snapshot.last_safe_error_code.value)
```

The property is read-only and returns a fresh frozen snapshot. It can be read
before a turn, during the active generation, from a reentrant event callback,
after terminal completion, and after `close()`. Applications need no root
import for the explicit model package and no factory signature changes.

Active identity follows the existing generation gate rather than a temporary
turn context mirror. Consequently a terminal or close callback observes no
retired generation as active. Legacy host session/turn strings remain valid;
Framework-owned IDs continue to normalize to the typed public identity forms.

The observation contains only correlation IDs, lifecycle state, phase,
closed state, queue/count facts, a redacted terminal summary, and the derived
safe error code. It excludes prompts, responses, transcripts, audio, queue
item IDs, artifacts, provider data, metadata, safe messages, credentials,
exceptions, filesystem paths, callbacks, threads, and clients.

```text
checkpoint: FW-RT6-10c Control B
baseline head: 3566ed618161b1212fb1a193cb4e27f663303863
exact corrective implementation surface: 7 files
diagnostics_snapshot: READ-ONLY / IMMUTABLE
idle/active/terminal/closed reads: SUPPORTED
reentrant callback read: SUPPORTED
new execution or diagnostics owner: False
root-public names: 127 / UNCHANGED
REALTIME_API_VERSION: 5.2.0 / UNCHANGED
MOTION_API_VERSION: 5.5.0 / UNCHANGED
provider execution: False
docs/v600_tasklist.md changed: False
FW-RT6-10c aggregate tasks: 0 / 9 CLOSED
Control B implementation: IMPLEMENTED / AWAITING_REVIEW
Control C: NOT_AUTHORIZED
commit / push: NOT_AUTHORIZED
```

No application migration is required beyond optionally reading the new
property.
<!-- FW-RT6-10c-B-PUBLIC-DIAGNOSTICS:END -->


<!-- FW-RT6-10d-A-CALLBACK-ISOLATION:BEGIN -->
## FW-RT6-10d Control A — callback, plugin-hook, and stage-failure policy

Control A adds the stable explicit package `framework.callback_isolation`.
It defines provider-neutral isolation policy and lock-free reference dispatch
only; it does not yet replace any public-session callback loop, legacy plugin
hook dispatcher, session lock boundary, or realtime stage execution path.

```python
from framework.callback_isolation import (
    CallbackBoundary,
    StageCriticality,
    callback_isolation_policy,
    stage_failure_policy,
)

public_policy = callback_isolation_policy(
    CallbackBoundary.PUBLIC_CALLBACK
)
critical_policy = stage_failure_policy(StageCriticality.CRITICAL)
```

### Public callback policy

A public callback is an observer, not an owner of session or runtime success.
One callback exception is isolated, the remaining stable registration snapshot
continues in order, and the exception cannot convert the session, runtime, or
already accepted terminal result into failure. Dispatch results contain only
boundary and count facts; they retain no callback object, return value, raw
exception, credential, provider payload, transcript, audio, private path,
thread, or client identity.

Runtime adoption must snapshot callbacks while holding the appropriate
registry lock, release that lock and every session operation/admission lock,
then invoke the stable snapshot. Reentrant control therefore never waits for a
session lock held by the callback that initiated it. Existing public rules stay
authoritative: a blocking turn call from the runtime thread remains a typed
rejection, while supported cancel and deferred close reentrancy remain intact.

### Plugin and motion hooks

Legacy `runtime["hooks"]` handlers keep registration order and support both
sync and async handlers. A handler failure is isolated per handler and later
handlers continue. This contract does not change plugin discovery,
configuration, registration, or `setup` / `on_start` / `on_stop` lifecycle
semantics.

The existing `invoke_motion_lifecycle_hook` remains the sole typed motion-hook
resolver. A motion-hook exception, malformed result, or correlation mismatch
continues to produce a public-safe failed resolver result, starts no
`MotionStage`, and changes no conversation terminal. Control A does not create
a second hook runner.

### Critical and non-critical stage failures

The selected voice-input owner and text-generation stage are critical to the
current primary operation. Their safely normalized failure fails that operation
with an existing typed public result, while the session remains open and the
runtime remains available for later work.

Voice output and motion are non-critical side effects. Their failure becomes a
typed degraded boundary result and cannot replace an existing conversation
terminal or erase a successful primary text response. Missing optional stages
remain capability facts rather than callback or plugin-hook failures.

```text
checkpoint: FW-RT6-10d Control A
baseline head: ac729f10f4875347f7b222ef55ac560ac9d76eb2
exact implementation surface: 5 files
stable explicit package: framework.callback_isolation
explicit exports: 12
public callback failure: ISOLATED / CONTINUE
plugin hook failure: ISOLATED / CONTINUE
motion hook failure: SKIP_MOTION / CONVERSATION_UNCHANGED
callback registry snapshot: LOCKED
callback invocation: SESSION_AND_REGISTRY_LOCKS_RELEASED
callback reentrancy: REQUIRED / DEADLOCK_FALSE
critical stages: voice_input + text_generation
non-critical stages: voice_output + motion
stage failure kills session/runtime: False
existing terminal replacement: False
runtime adoption: DEFERRED_TO_CONTROL_B
root isolation exports: 0 / UNCHANGED
framework root-public names: 127 / UNCHANGED
REALTIME_API_VERSION: 5.2.0 / UNCHANGED
MOTION_API_VERSION: 5.5.0 / UNCHANGED
provider/network/audio/microphone/playback/real VTS execution: False
docs/v600_tasklist.md changed: False
FW-RT6-10d aggregate tasks: 0 / 6 CLOSED
Control B: NOT_AUTHORIZED
Control C: NOT_AUTHORIZED
commit / push: NOT_AUTHORIZED
```

Control B must adopt these rules in the existing runtime owners. Control A
does not claim that current compatibility callback or legacy plugin-hook paths
already satisfy the aggregate acceptance conditions.
<!-- FW-RT6-10d-A-CALLBACK-ISOLATION:END -->


<!-- FW-RT6-10d-B-RUNTIME-ISOLATION:BEGIN -->
## FW-RT6-10d Control B — application callback and hook behavior

Applications may keep existing callback registration and session factory code.
TextChat, VoiceInput, Motion, and RealtimeSession callbacks now share the
accepted isolate-and-continue rule: one callback exception is contained, later
callbacks in the accepted snapshot still run in registration order, and the
primary operation keeps its truthful result.

Callbacks are invoked synchronously on the existing caller/runtime thread, but
not while the applicable callback-registry or RealtimeSession operation lock is
held. Supported same-thread reentrant operations therefore remain available.
RealtimeSession keeps cross-thread operation serialization while delivery is in
progress, so releasing the physical lock does not let a competing interrupt or
terminal operation overtake the accepted operation.

Legacy plugin hooks keep their existing registry and invocation API. Both sync
and async handlers are accepted; async values are awaited, each failure is
isolated independently, and later handlers continue. No plugin lifecycle or
motion-product mapping contract changes.

Host applications do not receive raw callback or stage exceptions. Critical
text-generation failures use the existing typed failed result for the current
operation. Optional voice-output and motion failures report degraded typed
results without replacing a successful primary response or an established
conversation terminal. The session and runtime remain available unless an
independent lifecycle operation closes them.

If a callback fails while the final close event is delivered,
`last_close_result` truthfully reports a callback-hub cleanup failure. The
session still stays closed and releases its callback registrations; repeated
close does not dispatch or clean up again.

```text
checkpoint: FW-RT6-10d Control B
baseline head: 5fd2f84b74a769d9158ca7785f98e3ea88f42a5a
exact implementation surface: 9 files
public sessions adopted: TextChat / VoiceInput / Motion / Realtime
legacy plugin hook path adopted: core.events.emit
public callback failure reaches caller/runtime: False
later callback after failure: CONTINUES
registration snapshot: STABLE
sync + async plugin handlers: SUPPORTED / ISOLATED
callback under session lock: False
callback reentrancy: PASS
operation ordering regression: False
critical stage result: FAILED CURRENT OPERATION / SESSION OPEN
non-critical stage result: DEGRADED / PRIMARY TERMINAL RETAINED
raw exception, credential, payload, transcript, audio retained: False
close cleanup truth: TYPED / SESSION REMAINS CLOSED
factory signatures: UNCHANGED
root-public names: 127 / UNCHANGED
REALTIME_API_VERSION: 5.2.0 / UNCHANGED
MOTION_API_VERSION: 5.5.0 / UNCHANGED
provider/network/audio/microphone/playback/real VTS execution: False
docs/v600_tasklist.md changed: False
FW-RT6-10d aggregate tasks: 0 / 6 CLOSED
Control B implementation: IMPLEMENTED / AWAITING_REVIEW
Control C: NOT_AUTHORIZED
commit / push: NOT_AUTHORIZED
```

Control B changes no root import or application migration requirement. Control
C aggregate acceptance and task closure remain separately authorized.
<!-- FW-RT6-10d-B-RUNTIME-ISOLATION:END -->


<!-- FW-RT6-11a-A-SESSION-COMPATIBILITY:BEGIN -->
## FW-RT6-11a Control A — v5 standalone-session compatibility contract

`framework.session_compatibility` is a stable explicit provider-neutral
package. It defines immutable compatibility profiles for the five existing
public sessions plus the policy required before any public field or method may
be deprecated. The package is lazy and adds no name to the `framework` root.

Compatibility is not deprecation. Existing v4/v5 application entry points
remain warning-free in v6.0 development. In particular, `ask()`,
`ask_stream()`, `listen_result()`, `create_output()`, `speak()`,
`apply_motion()`, `run_turn()`, `on_legacy_event()`, and all five `dispose()`
aliases remain accepted compatibility members. Importing the Framework,
constructing a session, or using one of those members emits no warning.

The four standalone facades use `v5_standalone` mode and retain their existing
public execution owners. Their contract labels remain frozen:

| Session | Mode | Contract label | Existing owner |
|---|---|---|---|
| `TextChatSession` | `v5_standalone` | `4.0` | `TextChatSession` |
| `VoiceInputSession` | `v5_standalone` | `5.2.0` | `VoiceInputSession` |
| `VoiceOutputSession` | `v5_standalone` | `v5.lazy_provider_adapter` | `VoiceOutputSession` |
| `MotionSession` | `v5_standalone` | `5.5.0` | `MotionSession` |

`RealtimeSession` has two explicit planning modes. The default/no-real-runtime
profile is `v5_skeleton`: its deterministic mock turn remains the compatibility
execution path. An explicit unified-runtime request selects `v6_unified` and
must never silently fall back to the v5 mock path when the requested runtime is
not executable. The same existing `RealtimeSession` remains the lifecycle,
event, generation, and terminal owner in both modes. Canonical v6 callbacks
continue through `on_event()`; applications requiring the exact lossy v5 event
vocabulary use the already accepted `on_legacy_event()` projection.

### Warning and removal policy

A future deprecated member requires a non-empty replacement, an explicit
`DeprecationWarning`, `stacklevel=2`, no import-time or construction-time
warning, an earliest removal major of 7 or later, and mandatory migration
evidence before removal. `FutureWarning` and `UserWarning` are not used for
this SDK boundary. No currently accepted compatibility member is deprecated by
Control A, and Control A emits no warning.

### Historical release-gate evidence

The following historical assertions describe source states that have already
been superseded by accepted additive work; the old gate files remain unchanged:

- the v5.1 factory gate requires the original four positional-or-keyword text
  factory parameters and rejects the later accepted keyword-only
  `project_root` addition;
- the v5.1 conformance gate allocates `TextChatSession` with `object.__new__`
  and then calls lifecycle code on an intentionally uninitialized instance;
- the v5.2 voice-input gate requires configured OpenAI STT to remain
  `REAL_STT_NOT_IMPLEMENTED`, which was superseded by the later guarded real
  STT implementation and its double/credential execution guards.

Control C must record migration evidence for those exact assertions instead of
rewriting historical release gates or reverting accepted additive behavior.
The v5.0 VoiceOutput, current v5.2 Realtime, and current v5.2 Motion gates remain
direct regressions. The accepted TextChat and VoiceInput compatibility tests
remain direct regressions as well. The full migration guide and new examples
remain FW-RT6-11c work.

```text
checkpoint: FW-RT6-11a Control A
baseline head: 182335063eabdd901095b4184f097e095eb7021d
exact implementation surface: 5 files
stable explicit package: framework.session_compatibility / LAZY
explicit exports: 10
session profiles: 5 / TYPED
standalone modes: v5_standalone
RealtimeSession default mode: v5_skeleton
RealtimeSession explicit unified request: v6_unified
silent fallback from v6_unified to v5 mock: False / CONTRACT
compatibility members warning: SILENT
future deprecated member warning: DeprecationWarning / stacklevel=2
import or construction warning: False
earliest removal major: 7
migration evidence before removal: REQUIRED
historical gate files changed: False
runtime source changed by Control A: False
factory signatures changed by Control A: False
root compatibility exports: 0 / UNCHANGED
framework root-public names: 127 / UNCHANGED
TEXT_CHAT_API_VERSION: 4.0 / UNCHANGED
VOICE_INPUT_API_VERSION: 5.2.0 / UNCHANGED
VOICE_OUTPUT_BOUNDARY_VERSION: v5.lazy_provider_adapter / UNCHANGED
REALTIME_API_VERSION: 5.2.0 / UNCHANGED
MOTION_API_VERSION: 5.5.0 / UNCHANGED
provider/network/audio/microphone/playback/real VTS execution: False
docs/v600_tasklist.md changed: False
FW-RT6-11a aggregate tasks: 0 / 6 CLOSED
Control B runtime adoption: NOT_AUTHORIZED
Control C aggregate acceptance: NOT_AUTHORIZED
FW-RT6-11b root-public cleanup: NOT_AUTHORIZED
FW-RT6-11c migration examples: NOT_AUTHORIZED
commit / push: NOT_AUTHORIZED
```

Control B must expose the accepted profile from each existing public session
without changing factory signatures, return values, event owners, or API
versions. Control A does not claim runtime adoption or aggregate acceptance.
<!-- FW-RT6-11a-A-SESSION-COMPATIBILITY:END -->


<!-- FW-RT6-11a-B-SESSION-COMPATIBILITY-ADOPTION:BEGIN -->
## FW-RT6-11a Control B — host-visible compatibility profiles

Five read-only `compatibility_profile` properties expose the accepted
provider-neutral compatibility facts from the existing public sessions. Host
applications may read the property on `TextChatSession`, `VoiceInputSession`,
`VoiceOutputSession`, `MotionSession`, or `RealtimeSession`, including after
the session is closed. The returned `SessionCompatibilityProfile` is immutable,
JSON-safe, and equal across repeated reads. Applications must not depend on
object identity.

The property is a lazy explicit-package boundary. Neither root import nor
session construction loads `framework.session_compatibility`; the first
property read does. It emits no warning and performs no provider, network,
audio, microphone, playback, VTube Studio, callback, event, or turn operation.

The mode table is exact:

| Session | Mode selection |
|---|---|
| `TextChatSession` | `v5_standalone` |
| `VoiceInputSession` | `v5_standalone` |
| `VoiceOutputSession` | `v5_standalone` |
| `MotionSession` | `v5_standalone` |
| `RealtimeSession` default or explicit false | `v5_skeleton` |
| `RealtimeSession(real_runtime_enabled=True)` | `v6_unified` |
| `RealtimeSession(config=RealtimeSessionConfig(real_runtime_enabled=True))` | `v6_unified` |

Realtime selection reports the explicit request, not later runtime
executability. Injected stages alone do not select unified mode. If an explicit
unified request cannot execute, the existing typed rejection remains truthful
and no deterministic mock fallback is manufactured.

The profile contains only the accepted compatibility fields. It does not
retain provider objects, credentials, provider payloads, transcripts, audio,
private paths, callbacks, threads, clients, or private runtime identities.
Factory signatures, constructor signatures, close/dispose/context-manager
behavior, legacy return and event shapes, root exports, and version labels are
unchanged.

```text
checkpoint: FW-RT6-11a Control B
baseline head: 149edb89e65409ce9c6854b39449d05e9ecfeb98
exact corrective implementation surface: 11 files
Control A implementation: cc7ba3b2a550e465e51227462a4158ebebde67fc
Control A acceptance sync: 149edb89e65409ce9c6854b39449d05e9ecfeb98
canonical builder: build_session_compatibility_profile / REUSED
public properties: 5 / READ_ONLY
property package load: LAZY
profile after close: READABLE
standalone profile count: 4 / v5_standalone
Realtime default profile: v5_skeleton
Realtime explicit-request profile: v6_unified
explicit request truth source: _real_runtime_requested / REUSED
silent unified-to-mock fallback: False
warning emission: False
profile runtime execution: False
private/provider identity retained: False
factory signatures changed: False
root compatibility exports: 0 / UNCHANGED
framework root-public names: 127 / UNCHANGED
TEXT_CHAT_API_VERSION: 4.0 / UNCHANGED
VOICE_INPUT_API_VERSION: 5.2.0 / UNCHANGED
VOICE_OUTPUT_BOUNDARY_VERSION: v5.lazy_provider_adapter / UNCHANGED
REALTIME_API_VERSION: 5.2.0 / UNCHANGED
MOTION_API_VERSION: 5.5.0 / UNCHANGED
Control A semantic sync: 2 files / CONTROL_B BOUNDARY ONLY
historical v5 gates changed: False
docs/v600_tasklist.md changed: False
FW-RT6-11a aggregate tasks: 0 / 6 CLOSED
Control B implementation: IMPLEMENTED / AWAITING_REVIEW
Control C aggregate acceptance: NOT_AUTHORIZED
commit / push: NOT_AUTHORIZED
```

Control B exposes compatibility truth only. It does not accept or close the
FW-RT6-11a aggregate; that remains Control C work after separate review.
<!-- FW-RT6-11a-B-SESSION-COMPATIBILITY-ADOPTION:END -->


<!-- FW-RT6-13a-INTEGRATED-FAKE-RUNTIME:BEGIN -->
## FW-RT6-13a host integration final acceptance sync

Host integrations keep their accepted ownership boundaries. Host audio is
represented by an opaque `VoiceInputAudioSource`; the fake suite never opens a
microphone or retains raw audio. The resulting typed transcript is passed to the
existing mock-safe realtime turn path, followed by a typed in-memory fake TTS
handoff and the existing mock motion adapter. Playback remains host-owned and is
not performed.

The same suite exercises user stop during response stream, user speech interrupt
during voice output, duplicate interrupt, late response delta, late TTS artifact,
late motion completion, queue overflow, session reset, session close during
active turn, post-close operation rejection, and exact event trace / terminal
result behavior. The integrated gate requires one retained terminal per turn and
actual stale-generation rejection.

```text
text-only normal turn: VERIFIED_BY_SUITE
host audio -> transcript -> text -> TTS -> motion: VERIFIED_BY_SUITE
exact event trace / terminal result: VERIFIED_BY_SUITE
implementation commit: 0e61ca4154a48f5b41999be40129579d44e21cde
acceptance-sync baseline: 0e61ca4154a48f5b41999be40129579d44e21cde
fake-only integrated suite: PASS
exactly-once terminal: PASS
stale rejection: PASS
network/provider/microphone/playback: False
real VTS execution: False
host playback side effect: False
production session/facade change: False
FW-RT6-13a tasklist state: 13 / 13 ACCEPTED
FW-RT6-13b exact contract review: AUTHORIZED_AFTER_SYNC_COMMIT_PUSH
FW-RT6-13b implementation: NOT_AUTHORIZED
acceptance-sync commit / push: NOT_AUTHORIZED
```
<!-- FW-RT6-13a-INTEGRATED-FAKE-RUNTIME:END -->


<!-- FW-RT6-11b-A-ROOT-PUBLIC-CLEANUP:BEGIN -->
## FW-RT6-11b Control A — application import inventory

Host applications continue to import supported contracts from `framework`.
The v6 application contract is the unordered 127-name inventory generated from
`framework.public_api.PUBLIC_API_NAMES` and recorded in
`docs/v600_root_public_api_manifest.json`. Application conformance must compare
name membership or the sorted manifest digest; it must not depend on a symbol's
numeric position in `framework.__all__`.

Of the 127 names, 112 are the preferred provider-neutral application surface.
The 15 `OpenAIVoiceInput*` names remain lazy root exports only for accepted v5.4
compatibility. Existing consumers may keep importing them without a warning,
but new host integration should use provider-neutral session, request, result,
capability, and adapter boundaries. New provider-specific names may not be
added to the Framework root without a separate exact contract review.

Control A does not establish a stable optional-provider namespace. In
particular, applications must not infer or depend on a `framework.providers`
package. Any future namespace must document its lifecycle and migration policy
before it can replace or supplement the frozen compatibility exports.

The dedicated Control A gate checks the machine-readable manifest against the
canonical source and `framework.__all__`, scans every public example for missing
or wildcard root imports, verifies the two contract documents' manifest facts,
and proves in a fresh process that resolving the 15 compatibility names remains
lazy with respect to provider SDKs and runtime modules. Drift fails the gate.

```text
checkpoint: FW-RT6-11b Control A
baseline head: 06e98b0024c2bafc1581d5e3349eae01c1929a8f
manifest schema: v6.root_public_api_manifest
root-public names: 127 / UNCHANGED
preferred provider-neutral names: 112
v5 provider compatibility names: 15 / PRESERVED / LAZY
root-public unordered SHA-256: 4b0c5a17621879fac7bb9f82c85f1bb722ce36a46e534be1179b6ae3e985dbf0
wildcard order application contract: NONE
stable optional provider namespace: NONE
docs/example/export drift: FAILS DEDICATED GATE
host migration required by Control A: False
provider/network/audio/microphone/playback/real VTS execution: False
Control A implementation: IMPLEMENTED / AWAITING_REVIEW
Control B: NOT_AUTHORIZED
aggregate acceptance: NOT_AUTHORIZED
commit / push: NOT_AUTHORIZED
```
<!-- FW-RT6-11b-A-ROOT-PUBLIC-CLEANUP:END -->


<!-- FW-RT6-11b-B-OPTIONAL-PROVIDER-NAMESPACE:BEGIN -->
## FW-RT6-11b Control B — optional provider import contract

Advanced consumers that require the accepted OpenAI voice-input contracts may
use the stable explicit module:

```python
from framework.providers.openai.voice_input import (
    OpenAIVoiceInputProviderAdapter,
)
```

Only `framework.providers.openai.voice_input` is the stable public provider
module. The intermediate `framework.providers` and
`framework.providers.openai` packages are empty namespace containers and do not
provide wildcard or direct provider-object exports. The voice-input module has
an exact 15-name `__all__` matching the frozen v5 root compatibility inventory.

Existing root imports remain valid, lazy, and warning-free throughout v6:

```python
from framework import OpenAIVoiceInputProviderAdapter
```

Both imports resolve the same class object. Control B does not require host
migration and does not authorize removal or deprecation of the root import.
New normal application integrations should still prefer the provider-neutral
`VoiceInputSession` and related request, result, capability, configuration, and
adapter boundaries. The optional namespace does not authorize direct provider
client construction in the normal host flow.

Importing the explicit namespace never imports the OpenAI SDK, creates a
client, reads a credential, resolves or reads audio, accesses a microphone,
performs network work, or executes transcription. The already accepted
explicit runtime policy gates remain required before any such work can occur.

```text
checkpoint: FW-RT6-11b Control B
baseline head: 644350479aa3dde264627978d555ef47a432cd3f
stable import: framework.providers.openai.voice_input
stable namespace exports: 15 / EXACT
root and namespace object identity: SAME / PASS
root-public names: 127 / UNCHANGED
preferred provider-neutral names: 112 / UNCHANGED
v5 provider compatibility names: 15 / PRESERVED / LAZY / SILENT
root-public unordered SHA-256: 4b0c5a17621879fac7bb9f82c85f1bb722ce36a46e534be1179b6ae3e985dbf0
wildcard order application contract: NONE
new provider-specific root exports: 0
host migration required by Control B: False
namespace import provider/network/audio/microphone execution: False
docs/example/export drift: FAILS DEDICATED GATE
Control B implementation: IMPLEMENTED / AWAITING_REVIEW
FW-RT6-11b aggregate tasks: 0 / 6 CLOSED
Control C aggregate acceptance: NOT_AUTHORIZED
commit / push: NOT_AUTHORIZED
```

Control B changes no session factory, return value, event owner, capability
truth, or API version. Aggregate task closure remains separate Control C work.
<!-- FW-RT6-11b-B-OPTIONAL-PROVIDER-NAMESPACE:END -->


<!-- FW-RT6-11c-A-MIGRATION-FOUNDATION:BEGIN -->
## FW-RT6-11c Control A — session migration foundation

The v5 standalone TextChat, VoiceInput, VoiceOutput, and Motion sessions remain
supported throughout v6. Applications migrate to `RealtimeSession` only when
they need a single owner for shared turn/generation identity, canonical events,
interrupt coordination, stale-result admission, terminal state, diagnostics,
and close/dispose results.

The default provider-free `RealtimeSession` remains the deterministic
`v5_skeleton` compatibility path. An explicit
`real_runtime_enabled=True` request reports `v6_unified` request truth but
cannot silently fall back to mock execution. Missing or unavailable
composition is represented by the existing typed construction and turn
results. Any mock fallback is a separate, visible host decision.

The canonical guide is `docs/v600_v5_to_v6_session_migration.md`. Control A
adds provider-free text-only and explicit unavailable/fallback examples. The
host-captured audio, interrupt/partial, local playback, and motion-hook examples
remain Control B.

```text
checkpoint: FW-RT6-11c Control A
baseline head: 7f0f66b11347257ac239982c4118fe8277c2a1e3
exact implementation surface: 7 files
migration guide: docs/v600_v5_to_v6_session_migration.md / PASS
text-only example: examples/app_v600_realtime_text_only.py / PROVIDER-FREE
unavailable fallback example: examples/app_v600_realtime_unavailable_fallback.py / EXPLICIT HOST CHOICE
example public import: framework root only / PASS
example import side effects: False / PASS
provider credential required: False / PASS
provider SDK import: False / PASS
provider/network/audio/microphone/playback/real VTS execution: False / PASS
default realtime compatibility mode: v5_skeleton / PRESERVED
explicit unified request mode: v6_unified / REQUEST TRUTH
silent unified-to-mock fallback: False / PASS
v5 standalone support removed or deprecated: False
runtime source changed: False
root-public names changed: False
factory signatures and return/event shapes: UNCHANGED
API and schema version labels: UNCHANGED
docs/v600_tasklist.md changed: False
FW-RT6-11c aggregate tasks: 0 / 8 CLOSED
Control B implementation: NOT_AUTHORIZED
Control C aggregate acceptance: NOT_AUTHORIZED
commit / push: NOT_AUTHORIZED
```

Control A changes no runtime or provider boundary. It does not claim real
unified orchestration, provider execution, microphone ownership, physical
playback stop, provider hard cancellation, partial streaming, or real motion.
<!-- FW-RT6-11c-A-MIGRATION-FOUNDATION:END -->


<!-- FW-RT6-11c-B-APP-EXAMPLES:BEGIN -->
## FW-RT6-11c Control B — application boundary examples

Applications can use the four Control B examples as migration templates while
retaining explicit ownership:

| Example | Application responsibility | Framework observation |
| --- | --- | --- |
| host-captured audio | capture, retain, and clean up private audio | opaque source ID and provider-neutral final result |
| interrupt/partial | decide when to interrupt and interpret subsystem facts | typed outer result plus terminal aggregate projection |
| local playback | own the player and any physical-stop result | host stop request and optional receipt acknowledgement |
| motion hook | own character/product lifecycle mapping | provider-neutral request and typed motion side effect |

The host-audio example uses the retained standalone `VoiceInputSession` because
the current unified runtime does not accept streaming audio chunks. The example
hands over no raw bytes or private path and uses only the deterministic fake
adapter.

For interrupt handling, `coordination_result.partial` means that explicitly
targeted subsystems returned different terminal outcomes. It is not evidence of
partial transcript/audio delivery or provider hard cancel. An outer
`not_implemented` result remains truthful when the aggregate contains no
effective cancellation.

For playback, `PLAYBACK_STOP_REQUESTED_TO_HOST` asks the app to act.
`acknowledge_host_playback_stop(...)` records receipt, not speaker or media
engine success. Physical playback remains entirely app-owned.

For motion, the hook maps existing canonical lifecycle notifications to
`MotionRequest | None`. Missing stage configuration remains typed
`not_configured`; motion failure cannot change or duplicate the conversation
terminal.

```text
exact Control B surface: 9 files
runtime or provider implementation changed: False
new examples: 4
new dedicated gate/test files: 2
contract/guide files updated: 3
example Framework import: public root only
provider credential required: False
provider SDK import: False
provider/network/audio-read/microphone/playback/real VTS execution: False
partial transcript/audio streaming implemented: False
physical playback stop claimed: False
conversation terminal replacement by motion: False
root-public names: 127 / UNCHANGED
FW-RT6-11c aggregate tasks: 0 / 8 CLOSED
Control B acceptance sync: NOT_AUTHORIZED
aggregate acceptance: NOT_AUTHORIZED
commit / push: NOT_AUTHORIZED
```

Control B is documentation, executable-example, and verification work only.
It adds no Framework runtime behavior or application-specific provider mapping.
<!-- FW-RT6-11c-B-APP-EXAMPLES:END -->


<!-- FW-RT6-12a-A-HOST-AUDIO-CHUNK:BEGIN -->
## FW-RT6-12a Control A — host audio chunk contract

Applications retain microphone and capture ownership. Control A provides
immutable public data types under `framework.voice_input_streaming` so a host
can describe an explicit format, assign one opaque stream ID, number chunks
from zero, mark ordered end-of-input, or request an out-of-band abort.

The host must not infer support from importability. It must consult a truthful
`VoiceInputStreamingCapability`; the default is unsupported, and the current
Framework runtime remains unsupported. A supported capability declares exact
accepted encodings plus maximum chunk bytes and maximum stream duration.

Raw bytes are deliberately absent from chunk `repr` and `as_dict()` output.
The host still owns the original bytes and cleanup. Abort means only a host
request at this contract layer; it does not prove provider cancellation or
audio disposal. End-of-input is ordered and uses the next expected sequence.

```text
stable namespace: framework.voice_input_streaming
audio capture owner: APPLICATION
audio bytes owner: APPLICATION
Framework microphone access: False
sequence start: 0
silent reorder/drop: FORBIDDEN
end-of-input: IN_BAND / NEXT_EXPECTED_SEQUENCE
abort: OUT_OF_BAND / NO_PROVIDER_HARD_CANCEL_CLAIM
typed rejection vocabulary: DEFINED / NOT_RUNTIME_ADOPTED
partial transcript delivery: NOT_IMPLEMENTED_BY_CONTROL_A
session method: NOT_IMPLEMENTED_BY_CONTROL_A
root-public names: 127 / UNCHANGED
provider/network/audio-read/microphone/playback/real VTS execution: False
FW-RT6-12a tasks: 0 / 7 CLOSED
Control B: NOT_AUTHORIZED
commit / push: NOT_AUTHORIZED
```

Control A is a public contract foundation only. Applications must continue to
use the accepted non-streaming `VoiceInputAudioSource` handoff until a later
control explicitly adopts streaming operations into a session.
<!-- FW-RT6-12a-A-HOST-AUDIO-CHUNK:END -->


<!-- FW-RT6-12a-B-HOST-AUDIO-STREAMING:BEGIN -->
## FW-RT6-12a Control B — host audio streaming integration

The application continues to own capture, device selection, buffer lifetime,
and physical stop. It may send bounded chunks to an explicitly configured
`VoiceInputSession`; Framework owns only validation, correlation, typed
acknowledgement/rejection, and transcript events.

Host requirements:

- configure one adapter before beginning a stream;
- use an explicit accepted audio encoding;
- send zero-based chunks in exact order;
- provide each chunk's duration in milliseconds;
- keep every chunk within advertised bytes and cumulative duration limits;
- use the next expected sequence for end-of-input;
- treat abort as cooperative invalidation, not provider/device hard-stop proof;
- observe partial/final text through canonical realtime callbacks;
- never log `VoiceInputAudioChunk.data`.

The explicit adapter boundary is `framework.voice_input_streaming_adapter`.
Its deterministic fake adapter is an offline integration fixture. Its partial
and final text are configured test observations; it never reads or decodes the
chunk data. Real provider streaming is not implied or executed by Control B.

```text
host audio capture ownership: APPLICATION / UNCHANGED
stream ordering/limits owner: FRAMEWORK
adapter/provider execution owner: CONFIGURED ADAPTER
default adapter: NONE / UNSUPPORTED
partial transcript event: CANONICAL V6 ONLY
final transcript result: VoiceInputSession.last_stream_result
host capture physically stopped by abort: NOT_CLAIMED
provider hard cancel: NOT_CLAIMED
raw bytes in event/result/public projection: False
backpressure/queue: NOT_IMPLEMENTED / FW-RT6-12b
RealtimeSession unified orchestration: UNCHANGED
root-public names: 127 / UNCHANGED
provider/network/audio-file/microphone/playback/real VTS execution: False
FW-RT6-12a tasks: 0 / 7 CLOSED
Control B acceptance sync / aggregate / commit / push: NOT_AUTHORIZED
```
<!-- FW-RT6-12a-B-HOST-AUDIO-STREAMING:END -->


<!-- FW-RT6-12b-A-APP-BACKPRESSURE:BEGIN -->
## FW-RT6-12b Control A — application backpressure contract

Applications must treat queue admission as an explicit ownership transfer.
Submitting audio input, a response delta, voice output, or an event-subscriber
delivery does not by itself prove that Framework accepted the work. A runtime
that adopts this contract must return a typed `BackpressureAdmissionResult`.
When capacity is reached, `reject_newest` leaves the new item with the caller,
returns `capacity_reached` with `retryable=True`, and emits a corresponding
non-silent `BackpressureOverflowEvent`.

The stable data-only vocabulary lives under `framework.backpressure`. Importing
that namespace does not create a queue or opt any runtime boundary into flow
control. Applications must inspect one truthful `BackpressureCapability` per
boundary; the default capability is unsupported and must not advertise limits.
A supported capability declares both `maximum_pending_count` and
`maximum_in_flight_count`, typed retryable rejection, and overflow events.

Pause and resume control only new admission. Pause does not cancel, dequeue,
dispose, or silently drop already accepted work. Closed boundaries reject
terminally. Contract objects retain only opaque item IDs and public-safe
metadata; raw audio, response text, voice payloads, and subscriber payloads do
not enter these public models.

```text
stable namespace: framework.backpressure
contract API: 6.0
explicit namespace exports: 12 / EXACT
boundaries: audio_input / response_delta / voice_output / event_subscriber
overflow policy: reject_newest
capacity rejection: TYPED / RETRYABLE / CALLER_RETAINS_NEW_ITEM
overflow event: REQUIRED_BY_SUPPORTED_CAPABILITY
silent drop: PROHIBITED
pause effect: NEW_ADMISSION_ONLY
accepted work cancellation/drop by pause: False
default/runtime adoption: UNSUPPORTED / CONTROL_B
root-public names: 127 / UNCHANGED
provider/network/audio-device/playback execution: False
FW-RT6-12b tasks: 0 / 6 CLOSED
Control A acceptance sync: NOT_AUTHORIZED
Control B / aggregate acceptance / commit / push: NOT_AUTHORIZED
```

Control A defines immutable provider-neutral contracts only. Existing
specialized voice-output queue and realtime-event history behavior remain
unchanged until an explicitly authorized runtime-adoption control.
<!-- FW-RT6-12b-A-APP-BACKPRESSURE:END -->


<!-- FW-RT6-12b-B-APP-BACKPRESSURE:BEGIN -->
## FW-RT6-12b Control B — application runtime backpressure

Control B adopts the accepted `framework.backpressure` vocabulary at four
concrete Framework-owned boundaries. Applications receive an immediate typed
rejection when admission is paused, closed, or at capacity; they do not wait
on an unbounded Framework queue and rejected work remains caller-owned.

`VoiceInputSession` exposes the `audio_input` capability and count-only
snapshot through `audio_input_backpressure_capability` and
`audio_input_backpressure_snapshot`. `pause_audio_input()` and
`resume_audio_input()` affect only new chunks. Existing
`send_audio_chunk()` results remain `VoiceInputStreamOperationResult`; a
backpressure rejection is also available from
`last_audio_input_backpressure_result` and its safe public metadata. Raw chunk
bytes never enter either result.

`RealtimeSession` owns the `response_delta` and `event_subscriber` delivery
controllers. Applications may inspect, pause, or resume either exact boundary
with `backpressure_capability()`, `backpressure_snapshot()`,
`pause_backpressure()`, and `resume_backpressure()`. A rejected event is not
assigned a committed sequence, retained in history, or delivered to a
subscriber.

The explicitly imported `BoundedVoiceSynthesisPendingQueue` adopts the
`voice_output` boundary. Its existing enqueue result stays compatible while
also carrying the generic typed result. Capacity remains `REJECTED_FULL`;
paused and closed admission are `REJECTED_PAUSED` and `REJECTED_CLOSED`.
Accepted pending work is retained across pause or close, and explicit clear is
the only pending-work withdrawal operation.

```text
runtime owner: framework.backpressure_runtime / EXPLICIT_ONLY
audio_input owner: VoiceInputSession / VoiceInputStreamRuntime
response_delta owner: RealtimeSession / RealtimeEventHub
event_subscriber owner: RealtimeSession / RealtimeEventHub
voice_output owner: BoundedVoiceSynthesisPendingQueue
overflow policy: reject_newest
capacity/paused rejection: TYPED / RETRYABLE / CALLER RETAINS
closed rejection: TYPED / TERMINAL
pause/resume cancellation or drop: False
accepted work silent drop: PROHIBITED
raw audio/text/event/request in public snapshot: False
root-public names: 127 / UNCHANGED
provider/network/audio-device/playback execution: False
FW-RT6-12b tasks: 0 / 6 CLOSED
Control B: IMPLEMENTED / AWAITING_REVIEW
Control B acceptance sync / aggregate / commit / push: NOT_AUTHORIZED
```
<!-- FW-RT6-12b-B-APP-BACKPRESSURE:END -->


<!-- FW-RT6-12c-A-APP-NATURAL-TURN:BEGIN -->
## FW-RT6-12c Control A — host-owned natural-turn extensions

Applications must treat every natural-turn extension as an independent,
experimental, default-off capability. The presence of
`framework.natural_turn` does not grant microphone permission, begin capture,
start a background monitor, load a provider, or opt a session into automatic
turn behavior.

The host application owns user consent, permission UI, device selection,
physical microphone capture and stop, background lifecycle, wake-word policy,
audio retention, and local signal-processing policy. A future supported
capability must be explicitly configured through an adapter and separately
authorized. Support for one extension must not be projected onto any other.

Applications should read one `NaturalTurnCapability` for each exact extension
and use `supported=False` as the safe fallback. They must not infer capability
from platform, provider, package availability, or the success of importing the
module. Capability metadata and projections must remain free of audio,
transcript, provider objects, credentials, private paths, and device handles.

```text
stable namespace: framework.natural_turn / EXPLICIT_ONLY
extensions: 7 / INDEPENDENT
default supported extensions: 0
default ownership: HOST APPLICATION
activation: EXPLICIT ONLY
permission UI/device/capture/background policy: HOST APPLICATION
Framework microphone/background/provider/network execution: False
RealtimeSession/VoiceInputSession adoption: False
root-public names: 127 / UNCHANGED
v6.0.0 P0 acceptance requirement: False
Control A acceptance sync: NOT_AUTHORIZED
Control B / aggregate acceptance / commit / push: NOT_AUTHORIZED
```
<!-- FW-RT6-12c-A-APP-NATURAL-TURN:END -->


<!-- FW-RT6-12c-B-APP-SESSION-CAPABILITIES:BEGIN -->
## FW-RT6-12c Control B — application capability observation

Applications may read `RealtimeSession.natural_turn_capabilities` to obtain
the exact immutable seven-extension inventory accepted by Control A. The
snapshot remains readable after close and is intentionally default-off:
`supported=False` for all seven entries, with host ownership and explicit
activation still required.

This property is not an activation or runtime surface. Applications must not
infer microphone permission, active capture, VAD, wake-word monitoring,
background execution, automatic next-turn capture, echo cancellation, or
noise suppression from its presence. No `configure_*`, `activate_*`, `start_*`,
or combined natural-turn method is added in this control.

The application continues to own consent, permission UI, physical capture and
stop, background lifecycle, retention, and local processing policy. A future
supported extension still requires its own exact contract and explicitly
reviewed adapter boundary.

```text
adoption owner: RealtimeSession / READ_ONLY
extensions: 7 / EXACT / INDEPENDENT
default supported: 0 / 7
activation/configuration API: NONE
VoiceInputSession adoption: False
factory signatures: UNCHANGED
root-public names: 127 / UNCHANGED
provider/network/audio-device/playback/background execution: False
FW-RT6-12c roadmap items closed: 0 / 7
Control B: IMPLEMENTED / AWAITING_REVIEW
Control B acceptance sync / aggregate / commit / push: NOT_AUTHORIZED
```
<!-- FW-RT6-12c-B-APP-SESSION-CAPABILITIES:END -->


<!-- FW-RT6-13b-GUARDED-REAL-RUNTIME:BEGIN -->
## FW-RT6-13b — host-owned guarded real-runtime final acceptance sync

Applications may explicitly import `framework.guarded_real_runtime` when they
need to preflight a host-owned four-stage real-runtime composition. The package
is not exported from the `framework` root. Existing factory signatures and the
127-name root-public manifest remain unchanged.

The host supplies four representation-hidden factories for real STT, streaming
LLM, TTS, and motion stages. Framework calls none of them until
`real_runtime_enabled=True` and `allow_provider_execution=True` are both set.
Missing configuration also fails before factory reach. This keeps normal import,
capability inspection, fake execution, and single-opt-in states provider-free.

Host factories exclusively own credentials, endpoints, model identities,
private paths, VTS authentication, and motion selectors. Applications must not
copy those values, raw provider payloads/exceptions/audio, or operator evidence
into Framework public metadata, results, exceptions, documentation, tests, or
committed configuration.

Each composition attempt returns four ordered provider-neutral stage results.
Applications may inspect reach booleans and fixed outcomes, but receive no
provider client, raw exception, or private configuration. The hidden ready
`RealtimeSessionConfig` is an ownership handoff, not evidence that a provider,
microphone, playback device, or VTS motion ran during preflight.

```text
namespace: framework.guarded_real_runtime / EXPLICIT_ONLY
real stages: voice_input / text_generation / voice_output / motion
double opt-in: real_runtime_enabled + allow_provider_execution
factory/preflight before double opt-in: False
private configuration/evidence source commit: FORBIDDEN
safe failure result: PROVIDER_NEUTRAL / COUNT_ONLY
root-public names: 127 / UNCHANGED
dedicated guarded-composition tests: 10 / PASS
related stage/session/integrated/root-public tests: 122 / PASS
full Framework unit suite: 801 / PASS
FW-RT6-13b tasklist state: 10 / 10 ACCEPTED
FW-RT6-13b: COMPLETED / VERIFIED / ACCEPTED / AWAITING_COMMIT_PUSH
FW-RT6-13c exact contract review: AUTHORIZED_AFTER_SYNC_COMMIT_PUSH
FW-RT6-13c implementation: NOT_AUTHORIZED
acceptance-sync commit / push: NOT_AUTHORIZED
```
<!-- FW-RT6-13b-GUARDED-REAL-RUNTIME:END -->


<!-- FW-RT6-13c-REAL-RUNTIME-OPERATOR:BEGIN -->
## FW-RT6-13c — application-owned real-stage final acceptance sync

Applications receive no new runtime or facade API in FW-RT6-13c. The new
operator command coordinates the already accepted real STT, streaming LLM,
TTS, host playback handoff, and VTube Studio boundaries only after a clean,
synced `main` checkout, exact dependency pins, an outside-repository private
configuration, and explicit execution/privacy confirmations.

`RealtimeSession` real turn orchestration remains unavailable and unchanged.
The application/operator owns physical playback and stop confirmation; the
Framework records request/ack facts but never claims it stopped a device.
Likewise, LLM interruption is cooperative future-delivery suppression and does
not claim provider hard cancellation.

Credential values, actual private paths, audio, transcript/LLM text, provider
payloads, raw exceptions, model names, voice identities, hotkeys, selectors,
and evidence must never enter public metadata, console output, committed files,
or screenshots attached to public review. The separately authorized real run
completed all nine scenarios, and the independent exact-allowlist verifier
accepted its private evidence without importing that evidence into this sync.

```text
checkpoint: FW-RT6-13c / FINAL_ACCEPTANCE_SYNC
baseline head: cf660a0c4eb4373f21dfdd779a5f98b64457d791
implementation commit: 8a4c4cabfd1360bb9645c0ffb07efa856ec9322b
acceptance-sync baseline: 8a4c4cabfd1360bb9645c0ffb07efa856ec9322b
status: COMPLETED / REAL_EXECUTED / VERIFIED / ACCEPTED / AWAITING_COMMIT_PUSH
exact acceptance-sync surface: 6 files
application API changes: 0
production Framework source changes: 0
root-public names: 127 / UNCHANGED
RealtimeSession real orchestration changed/enabled: False
host playback ownership: APPLICATION / OPERATOR
provider hard cancel claimed: False
physical playback stop claimed by Framework: False
canonical scenarios closed: 9 / 9 ACCEPTED
dedicated provider-free tests: 15 / PASS
related stage/session/provider-neutral tests: 200 / PASS
full Framework unit suite: 816 / PASS
real operator execution: COMPLETED / OPERATOR_CONFIRMED
private evidence validation: ACCEPTED_BY_INDEPENDENT_VALIDATOR
private evidence imported/read by acceptance sync: False
private values or paths exposed: False
raw audio/payload/exception/text exposed: False
private model/hotkey/selector exposed: False
repository clean after real operator run: True
FW-RT6-13c tasks: 9 / 9 ACCEPTED
FW-RT6-14a exact contract review: AUTHORIZED_AFTER_SYNC_COMMIT_PUSH
FW-RT6-14a implementation: NOT_AUTHORIZED
commit / push: NOT_AUTHORIZED
```
<!-- FW-RT6-13c-REAL-RUNTIME-OPERATOR:END -->


<!-- FW-RT6-14a-AGGREGATE-CONFORMANCE:BEGIN -->
## FW-RT6-14a — application integration aggregate conformance

Applications receive no new API or runtime behavior from FW-RT6-14a. The
provider-free aggregate gate verifies the frozen root surface, isolated import,
truthful capability projection, event and terminal ordering, stale completion
rejection, interrupt/TTS work control, recursive public redaction, and the five
accepted standalone compatibility profiles.

The gate runs twelve dedicated tests, eleven explicitly classified
current-compatible smoke dependencies, and the complete current 828-test unit
suite. It does not replay historical HEAD-frozen smoke artifacts as if they
were current contracts. The complete 93-file `smoke_v600` inventory is instead
classified as two current standalone smokes and 91 historical source-evidence
files.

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
root-public names: 127 / UNCHANGED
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

The host retains every previously accepted ownership boundary. Import and gate
execution do not inspect credentials, instantiate provider clients, read real
operator evidence, access devices, or perform network, playback, or VTS work.
After this exact five-file sync is committed, pushed, and remotely verified,
only FW-RT6-14b exact contract review is authorized.
<!-- FW-RT6-14a-AGGREGATE-CONFORMANCE:END -->


<!-- FW-RT6-14b-DOCUMENTATION-FREEZE:BEGIN -->
## FW-RT6-14b — host integration documentation freeze candidate

FW-RT6-14b freezes documentation without changing application API or runtime
behavior. Host applications should migrate by capability and typed result, not by
package version, provider name, credential presence, or optional SDK import.

### Host integration sequence

1. Create the default provider-free session or explicitly request the guarded real
   composition.
2. Inspect `construction_result`; an incomplete or failed composition keeps real
   controls unavailable.
3. Inspect `capabilities()` and render only independently supported controls.
4. Correlate canonical events by session ID, turn ID, generation ID, and monotonic
   sequence.
5. Accept exactly one terminal turn outcome and reject late artifacts.
6. Treat interruption as cooperative unless hard cancellation is explicitly
   advertised.
7. Stop host-owned playback in response to the matching request, then acknowledge
   that request; do not acknowledge before stop/invalidation.
8. Reset or close through the typed lifecycle boundary and ignore sanitized stale
   callbacks after terminalization.

### Ownership remains explicit

| Concern | Owner |
| --- | --- |
| Session/turn/generation identity and terminal contract | Framework |
| Capability snapshot and canonical public events | Framework |
| Pending TTS work control and late-artifact rejection | Framework boundary |
| Microphone/device capture | Host application |
| Physical media playback and actual device stop | Host application |
| Credentials, provider configuration, and SDK lifecycle | Private adapter/operator boundary |
| Character-specific VTS hotkey/motion mapping | Host/plugin/operator |
| Private operator evidence | Outside the repository |

The FW-RT6-13c real operator acceptance completed its dedicated scenarios but did
not execute or enable production unified provider orchestration through
`RealtimeSession`. The framework does not claim provider hard cancel or physical
playback stop.

Current frozen integration documents are
[`advanced_runtime.md`](advanced_runtime.md),
[`v600_v5_to_v6_session_migration.md`](v600_v5_to_v6_session_migration.md), and
[`v600_capability_event_error_reference.md`](v600_capability_event_error_reference.md).

```text
checkpoint: FW-RT6-14b / IMPLEMENTATION_CANDIDATE
baseline head: 7d65771784ddc5409076909f874d098758486d98
status: IMPLEMENTED / VERIFIED / AWAITING_REVIEW
exact implementation surface: 8 files
production Framework source changes: 0 files
test source changes: 0 files
root-public names: 127 / UNCHANGED
default realtime profile: v5_skeleton / PROVIDER_FREE
explicit unified profile: v6_unified / GUARDED
provider hard cancel claimed: False
Framework physical playback stop claimed: False
provider/network/microphone/playback/VTS execution: False
private configuration/evidence read or written: False
FW-RT6-14b canonical tasks: 0 / 8 CLOSED / UNCHANGED
FW-RT6-14b final acceptance sync: NOT_AUTHORIZED
FW-RT6-14c implementation: NOT_AUTHORIZED
commit / push: NOT_AUTHORIZED
```

The documentation-freeze checker verifies only public repository source. It does
not import private real-operator evidence, inspect `.env`, or execute providers and
devices. v6.0.0 remains not released until separately authorized FW-RT6-14c work.
<!-- FW-RT6-14b-DOCUMENTATION-FREEZE:END -->


<!-- FW-RT6-14b-FINAL-ACCEPTANCE-SYNC:BEGIN -->
## FW-RT6-14b — host integration final acceptance sync

The host integration freeze is accepted without changing application API,
runtime behavior, stage ownership, or real-execution authorization.

```text
checkpoint: FW-RT6-14b final acceptance sync
acceptance-sync baseline head: 72cfa09f6551e1fc3d042777733627c900237cdc
implementation commit: 72cfa09f6551e1fc3d042777733627c900237cdc
implementation: COMPLETED / VERIFIED / COMMITTED / PUSHED / REMOTELY_VERIFIED
final acceptance-sync exact surface: 8 files
application API changes: 0
production Framework source changes: 0 files
test source changes: 0 files
root-public names: 127 / UNCHANGED
host microphone ownership: UNCHANGED
host physical playback ownership: UNCHANGED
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

After this exact sync is committed, pushed, and remotely verified, FW-RT6-14b
is closed. Only FW-RT6-14c exact contract review becomes authorized; package,
tag, publication, and release execution remain separately gated.
<!-- FW-RT6-14b-FINAL-ACCEPTANCE-SYNC:END -->

<!-- FW-RT6-14c-DETERMINISTIC-RELEASE:BEGIN -->
## FW-RT6-14c package and app contract

```text
source version: 6.0.0
latest published release: 5.5.0 / UNCHANGED
runtime behavior changes: 0
root-public names: 127 / UNCHANGED
exact committed membership: PASS
deterministic rebuild: PASS
duplicate entry rejection: PASS
private artifact rejection: PASS
package-import smoke: PASS
tag / push / GitHub Release: NOT_AUTHORIZED
```

Host integrations continue to use the root-public v5/v6 contracts. Release
tooling does not read app/provider configuration, execute providers/devices, or
transfer ownership of playback, cancellation, or VTS behavior.
<!-- FW-RT6-14c-DETERMINISTIC-RELEASE:END -->

<!-- FW-RT6-14c-RELEASE-STATUS-SYNC:BEGIN -->
## FW-RT6-14c release-status acceptance sync

```text
implementation commit: 9ffa623d21e6096213c9beb504f4c06150aeba8f
implementation: COMMITTED / PUSHED / REMOTELY_VERIFIED
release-status sync commit: 6d83dac01ff406b258e611447ade4c03191b7c95
release-status sync: COMMITTED / PUSHED / REMOTELY_VERIFIED
verified package controls: 7 / 7 ACCEPTED
FW-RT6-14c canonical tasks: 7 / 14 ACCEPTED
runtime behavior changes: 0
root-public names: 127 / UNCHANGED
pre-tag readiness: READY_FOR_OFFICIAL_PACKAGE_BUILD_AND_STRICT_CHECK
strict tag readiness: NOT_RUN
official ZIP + SHA-256 sidecar: NOT_WRITTEN
annotated tag / push / GitHub Release: NOT_AUTHORIZED / NOT_RUN
```

The accepted controls are provider-free build/membership/determinism/archive
safety/import/release-note controls. Host integration contracts and ownership
boundaries remain unchanged. Strict and public-release controls are not inferred
from implementation acceptance.
<!-- FW-RT6-14c-RELEASE-STATUS-SYNC:END -->

<!-- FW-RT6-14c-PRE-TAG-READINESS:BEGIN -->
## FW-RT6-14c pre-tag application checkpoint

The remotely verified release-status sync at
`6d83dac01ff406b258e611447ade4c03191b7c95` establishes the clean source
baseline for the final package. This checkpoint changes no app API, production
Framework behavior, test source, provider path, playback ownership, or VTS
ownership.

```text
pre-tag baseline: 6d83dac01ff406b258e611447ade4c03191b7c95
pre-tag exact surface: 7 files
source version: 6.0.0
latest published release: 5.5.0 / UNCHANGED
root-public names: 127 / UNCHANGED
FW-RT6-14c canonical tasks: 7 / 14 ACCEPTED
official package build + strict readiness: READY_FOR_SEPARATE_EXECUTION
official ZIP + SHA-256 sidecar: NOT_WRITTEN
annotated tag / push / GitHub Release: NOT_AUTHORIZED / NOT_RUN
```
<!-- FW-RT6-14c-PRE-TAG-READINESS:END -->

<!-- FW-RT6-14c-FINAL-ACCEPTANCE-SYNC:BEGIN -->
## FW-RT6-14c final published-release application contract

The public v6.0.0 Release was created from the reviewed release commit. The
post-release metadata sync changes no application API, runtime behavior,
provider/device execution path, playback ownership, cancellation ownership,
or VTS ownership.

```text
source version: 6.0.0
latest published release: 6.0.0
release commit: 61e15f62d1ecc5faee016abae82200f8de56c5dd
release tag: v6.0.0 / PUSHED / VERIFIED
GitHub Release: PUBLIC / VERIFIED
official ZIP + SHA-256 sidecar: 2 ASSETS / VERIFIED
official ZIP SHA-256: 6b303dba53830dc9bd65ec881bac6f498dbf80f0d0adf1385cea728a86e066f2
published asset redownload: VERIFIED
clean tree confirmation: VERIFIED
FW-RT6-14c canonical tasks: 14 / 14 ACCEPTED
runtime behavior changes: 0
root-public names: 127 / UNCHANGED
final acceptance sync: AWAITING_SYNC_COMMIT_PUSH
```

Applications continue to gate real execution from runtime capabilities rather
than package version or publication status.
<!-- FW-RT6-14c-FINAL-ACCEPTANCE-SYNC:END -->
