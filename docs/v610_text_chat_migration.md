# Text chat migration guide

**Latest published release** v6.0.0. The development source reports **6.1.0 /
Text Chat API 4.1**. The candidate is unpublished. **Public raw is
DISABLED.** This guide describes the development source before release. It
is not a guide to a released v6.1.0 package.

See the [public facade](public_facade.md#current-text-chat-contract),
[app integration contract](app_integration_contract.md),
[API design](v610_api_design.md) and [acceptance records](v610_tasklist.md).
For a complete character example, see [streaming text chat](../examples/app_streaming_text_chat.py).
For vendor pins, model settings and cost examples, see the
[DesktopMina and VoiceMystery migration guide](v610_application_migration.md).

The Python snippets share imports and helper functions from earlier sections. Reading a snippet performs no generation. In a configured application,
calling `ask`, iterating `ask_stream` or calling `ask_result` can send a
request. Run only the operation you intend. The offline checks use local
test doubles and never send a request to a provider.

## A. Keep an existing conversation

The default call keeps character mode and the 1,000-token limit. The
`chat` route uses Gemini first and can fall back to Grok. The context manager
closes the session on exit. Each call below is a separate turn. Use
`ask` for one string or `ask_stream` for successive string chunks.

```python
from framework import create_text_chat_session

with create_text_chat_session() as chat:
    reply = chat.ask("Introduce yourself briefly.")
    follow_up = "".join(chat.ask_stream("What would you like to discuss?"))
```

The original positional order is `preset, character_name, provider, model`.
Keep `project_root` keyword-only. It locates preset and character resources.
Here `project_root` is the application's existing resource directory.

```python
with create_text_chat_session(
    "text_chat", "default", "openai", "gpt-4o-mini", project_root=project_root
) as chat:
    reply = chat.ask("Say hello.")
```

## B. Choose a provider and check the output limit

A model name alone leaves character mode on the default route and is ignored.
To select a model directly, specify its provider. With a provider and no model,
the development source chooses the following defaults.

| Provider | Default model | Maximum explicit limit in FW |
| --- | --- | ---: |
| openai | gpt-6-luna | 128,000 |
| google (alias gemini) | gemini-3.1-flash-lite | 65,536 |
| xai (alias grok) | grok-4.3 | 128,000 (provisional) |

The Gemini preview model `gemini-3.1-flash-lite-preview` also allows 65,536.
Luna uses reasoning effort `none`. The default Grok catalog role `grok_fast`
uses `none`. Directly naming `grok-4.3` omits the effort option. The public
factory has no `reasoning_effort` parameter.

A supplied legacy name stays explicit, including a name filled in by an app
when its setting is empty. Updating FW alone leaves that choice in place.
Changing the app's model setting is a separate migration step. Check service
availability for older names. Older FW versions may lack the request options
a new model needs, so changing the name alone is insufficient.

Omission or `None` preserves the legacy limit. An explicit limit must be a
positive `int` excluding `bool`. Even an explicit 1,000 runs capability checks.
FW checks all candidates before engine creation, so the default route allows
at most 65,536. Unsupported models and excessive limits raise
`FacadeProviderError` without clamping. Invalid inputs raise
`FacadeConfigError`. Do not assume support for unknown models.

```python
with create_text_chat_session(provider="openai", max_output_tokens=1000) as chat:
    selected_model = chat.info.model
```

## C. Read results across versions

Before using new keywords, check the installed signature and the documented
capabilities of the exact build. The example takes a deployment decision
`supports_luna_limit` from that review. Check the exact build and its capabilities before using new settings. A signature
cannot establish raw availability. Stop on incompatible installations.

```python
import inspect
import framework
from framework.version import TEXT_CHAT_API_VERSION

def require_compatible_build(supports_luna_limit):
    params = inspect.signature(framework.create_text_chat_session).parameters
    if (framework.__version__, TEXT_CHAT_API_VERSION) != ("6.1.0", "4.1"):
        raise RuntimeError("Check the installed text chat contract.")
    if not supports_luna_limit or any(
        name not in params or params[name].kind != inspect.Parameter.KEYWORD_ONLY
        for name in ("max_output_tokens", "response_mode")
    ):
        raise RuntimeError("This build lacks the required generation support.")
```

New text compatibility profiles use 4.1. Restoring a saved 4.0 text profile
preserves 4.0. Other text versions are rejected.

The root retains 127 exports. `TextChatResult` is available there.
Use the result module for the two additional types on the development source.

```python
from framework import TextChatResult
from framework.text_chat_result import TextChatFinishReason, TextChatUsage

legacy = TextChatResult("completed", "Hello", None, None, False, {})
```

The old six positional fields still work. The keyword-only additions
`finish_reason` and `usage` bring `fields` and `asdict` to eight entries.
Extract the original keys explicitly for a six-key consumer. Use safe
attribute access when reading results from older projects.

```python
def read_result(result):
    keys = ("outcome", "text", "public_error_code", "safe_message",
            "retryable", "public_metadata")
    original = {key: getattr(result, key) for key in keys}
    reason = getattr(result, "finish_reason", "unknown")
    usage = getattr(result, "usage", None)
    return original, reason, usage
```

Reasons are `stop`, `length`, `refused`, `content_filter`, `interrupted`,
`error` and `unknown`. Character success depends on the returned text.
A reply can be `completed` with `length` or `unknown`. For a task requiring
a complete answer, apply a stricter application rule.

```python
def complete_text(result):
    _, reason, usage = read_result(result)
    if result.is_completed and reason == "stop" and result.text and result.text.strip():
        return result.text
    return None

with create_text_chat_session(provider="openai") as chat:
    result = chat.ask_result("Write a short outline.")
    accepted = complete_text(result)
```

Usage holds `input_tokens`, `output_tokens` and `total_tokens`. Keep reported
zeroes and preserve missing counters as `None`. Invalid types, bool and
negative counts are missing. All missing gives `usage=None`. Each counter
uses the last valid value from the final attempt only. Do not sum cumulative
reports or fallback attempts, infer missing totals or add reasoning twice.

## D. Separate conversation and long-form generation

Use distinct sessions in the same process. This example uses character mode
for both, with independent settings and histories. The long-form request
uses a test value of 8,192. It gives no guarantee of visible length, cost
or service limits. Character processing can remove emotion tags. A stop
check cannot guarantee verbatim output or valid structure.

```python
with create_text_chat_session(provider="openai") as conversation, \
     create_text_chat_session(provider="openai", max_output_tokens=8192) as writer:
    greeting = conversation.ask("Say hello.")
    draft = complete_text(writer.ask_result("Draft a chapter outline."))
    if draft is None:
        writer.reset()
    else:
        response = conversation.ask("Continue our conversation.")
```

Discard an unsuccessful draft. Reset only the session whose history should
be cleared. Closing both sessions releases their resources. Neither session
changes global defaults. Choose this workflow independently of any raw request.

## E. Raw migration design

**Public raw is DISABLED.** The signature accepts the mode name, but the
current factory rejects it before engine creation, SDK generation or fallback.
The following snippet demonstrates the rejection boundary. It sends no prompt.

```python
from framework import FacadeProviderError

def check_raw_rejection():
    try:
        with create_text_chat_session(
            provider="openai", model="gpt-6-luna",
            max_output_tokens=8192, response_mode="raw",
        ):
            raise RuntimeError("Review the changed capability before proceeding.")
    except FacadeProviderError:
        return "Raw mode is unavailable. Stop."
```

**NOT RUN on current public build**

**future only after separate enablement**

This conditional design requires a separately enabled and verified model.
The application must establish that capability before calling this function.
A rejection ends the operation. There is no retry, switch or character downgrade.

```python
def future_document(prompt, verified_raw_support):
    if verified_raw_support is not True:
        return None
    with create_text_chat_session(
        provider="openai", model="gpt-6-luna",
        max_output_tokens=8192, response_mode="raw",
    ) as writer:
        return complete_text(writer.ask_result(prompt))
```

The internal design was tested offline. It requires a direct provider and
allows zero or one FW attempt. SDK retries are separate. Physical HTTP and
billing limits remain unproven. The framework buffers the unmodified UTF-8
body up to 16 MiB (16,777,216 bytes). This is a body limit. Publication
requires a nonblank stop, natural termination, release and history commit.
Only successful history is committed. Failure, reset and close isolate
uncommitted text. Gemini performs no additional summary. Successful
`ask_stream` yields the full body once. Non-success yields no body.

## F. Decide what to adopt

For the future raw path, apply the following outcomes. See the 4d and 6b
[acceptance records](v610_tasklist.md) for competing terminal conditions.

| Condition | Result |
| --- | --- |
| stop with nonblank text and completed lifecycle | completed |
| length | failed |
| refused | rejected |
| content_filter | blocked |
| unknown, exception, incomplete, oversize or blank body | failed |
| explicit interrupt or reset | interrupted |
| close | failed with public error code session_closed |

Reject every non-success body. A `retryable` flag grants no automatic retry.
Even on success, the app must check JSON syntax, schema, content and consistency.
FW does not enforce a JSON Schema, repair a document, regenerate it or decide
whether a VoiceMystery case is acceptable.

The 7e evidence covers one successful direct Luna character request. Usage,
actual charges and physical HTTP count are UNKNOWN. Gemini, Grok and raw live
checks were NOT_RUN. T610-25 passed within its offline simulation and migration
documentation scope; actual app adoption remains unverified.

As of 2026-12-27, Phase 8c verified the private candidate offline, including
1,223 passing tests on the extracted framework and a separate wheel check.
The application guide records the model and cost differences. Formal release,
app vendor and version updates, and validation of the packaged apps still
require separate approval. Neither app has adopted this candidate through 8c.
