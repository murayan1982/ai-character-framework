# Migrating DesktopMina and VoiceMystery to framework 6.1.0

**Planning only · 2026-12-27.** Both apps pin the latest published framework,
**v6.0.0**. Source 6.1.0 (Text Chat API 4.1) is unpublished. Keep the installed
bundle intact. Today you can check which setting wins and plan the change
without starting either app or sending a request.

**The key difference is who fills in a blank OpenAI model.** DesktopMina
delegates to the framework. VoiceMystery fills in `gpt-4o-mini` before the
framework sees the request. A vendor update alone would leave that choice in place.

OpenAI's [deprecation schedule](https://developers.openai.com/api/docs/deprecations)
lists **January 14, 2027** as the planned API shutdown for both `gpt-4o-mini`
and `gpt-4o-mini-2024-07-18` (notice dated October 14, 2026). The suggested
replacement is [gpt-6-luna](https://developers.openai.com/api/docs/models/gpt-6-luna).
Allow time for app rollout and user updates. Plan conversation migration
independently of any future scenario generation trial.

## Choose the model before changing the bundle

The table assumes the OpenAI provider and a future approved 6.1.0 integration.
The app behavior comes from the pinned revisions linked below. No explicit
legacy identifier is silently rewritten.

| Effective model setting | DesktopMina passes | VoiceMystery passes today | Decision for an app update |
| --- | --- | --- | --- |
| Missing, empty or whitespace only | `None` → FW selects `gpt-6-luna` | `gpt-4o-mini` | Keep DesktopMina delegation. Change the VoiceMystery default. |
| Explicit `gpt-4o-mini` or dated ID | The selected legacy ID | The selected legacy ID | Ask the user to replace the effective override before shutdown. |
| Explicit `gpt-6-luna` | `gpt-6-luna` | `gpt-6-luna` | Preserve the selection and verify the request fields offline. |
| Another explicit model | The selected model | The selected model | Check provider compatibility and pricing separately. |

Both apps select a provider. On the general FW character interface, a model
without a provider is ignored. The default `chat` route tries Gemini
(`gemini-3.1-flash-lite`) first and can fall back to Grok (`grok-4.3`).
Specifying a provider selects it directly. An explicit model then takes
precedence over its default. A direct OpenAI request does not use that
Gemini-to-Grok route.

### DesktopMina

Review [vendor and version checks](https://github.com/murayan1982/DesktopMina/blob/cc0ec15c944573934890a9f3656838aa539a6b75/framework_chat.py#L13-L30)
and [session arguments](https://github.com/murayan1982/DesktopMina/blob/cc0ec15c944573934890a9f3656838aa539a6b75/framework_chat.py#L40-L55).

- `DESKTOPMINA_PROVIDER` defaults to `openai`. The other choices are `gemini`
  and `grok`. The app trims `DESKTOPMINA_MODEL` and converts an empty result
  to `None`. A provider-specific default applies only after that conversion.
- Inspect the process environment first, then the app and vendor dotenv
  layers. Later layers do not override an existing value. A user who pinned
  the old ID must change the winning setting. Keep credentials out of reports.
- The app looks under `vendor/ai-character-framework-6.0.0` and checks
  `__version__` against `6.0.0`. Update both together in a separately approved
  app change. Keep the app root as `project_root`, the Mina character, and
  character mode with the default 1,000-token limit.
- Preserve the [reply boundary](https://github.com/murayan1982/DesktopMina/blob/cc0ec15c944573934890a9f3656838aa539a6b75/framework_chat.py#L186-L190).
  Forward a reply only when `ask_result` has `is_completed` and truthy
  `text`. Otherwise keep the safe error mapping. Never forward diagnostics.

**Independent demo regression.** Phase 7d used an extracted C# harness.
In order, the counters measured FrameworkChat construction, SendAsync,
StartWorker and Exchange. Demo returned the expected sample with **0/0/0/0**.
The normal control gave **1/1/1/1**. The last two counters stood in for
Python startup and generation. The UI and real worker never ran. Repeat
both branches offline on the proposed app build, verify the sample, and
fail the demo check if it enters any generation path. T610-24 passed within
the existing offline scope.

### VoiceMystery

[Configuration](https://github.com/murayan1982/VoiceMystery/blob/9a2e64ff3961e9e47968060b324eed51568e35f6/bridge/config.py#L144-L178)
uses the first layer containing each name, even when the value is blank.
Priority runs from process environment to app dotenv, FW dotenv and defaults.
A blank higher layer can hide a lower model setting.

| `VOICEMYSTERY_PROVIDER` | FW provider | Missing or blank `VOICEMYSTERY_MODEL` |
| --- | --- | --- |
| `openai` (default) | `openai` | The app inserts `gpt-4o-mini`. |
| `gemini` | `gemini` | Configuration error before an SDK request. |
| `xai` | `grok` | Configuration error before an SDK request. |

For an approved update, prefer an explicit Luna default for OpenAI while
preserving nonblank user selections. Delegation to FW would also require
changing the [required string field](https://github.com/murayan1982/VoiceMystery/blob/9a2e64ff3961e9e47968060b324eed51568e35f6/bridge/config.py#L60-L64)
and checking every consumer before allowing `None`. Retain both non-OpenAI
validation errors.

Update the [configuration path](https://github.com/murayan1982/VoiceMystery/blob/9a2e64ff3961e9e47968060b324eed51568e35f6/bridge/config.py#L14-L17)
and [runtime path and FW_VERSION](https://github.com/murayan1982/VoiceMystery/blob/9a2e64ff3961e9e47968060b324eed51568e35f6/bridge/framework_runtime.py#L21-L23)
together. Both currently select `vendor/ai-character-framework-6.0.0` and
the runtime requires `6.0.0`. Preserve the [isolated worker and origin checks](https://github.com/murayan1982/VoiceMystery/blob/9a2e64ff3961e9e47968060b324eed51568e35f6/bridge/framework_runtime.py#L87-L168),
the allowlisted child environment, disabled dotenv loading, no bytecode writes
and live permission checks. Keep credentials scoped to the selected provider
and restore the environment after use. The [factory call](https://github.com/murayan1982/VoiceMystery/blob/9a2e64ff3961e9e47968060b324eed51568e35f6/bridge/framework_runtime.py#L209-L253)
passes both provider and model. A model change never grants execution permission.

## Separate conversation from scenario acceptance

| VoiceMystery role | Session plan | Output limit in the 7d simulation |
| --- | --- | --- |
| `CHARACTER_RESPONDER` | P1 character conversation | 1,000 |
| `INTENT_ANALYZER` | P1 character conversation | 1,000 |
| `DEDUCTION_ANALYZER` | P1 character conversation | 1,000 |
| `SCENARIO_GENERATOR` | Future dedicated raw session with a direct provider | 8,192 test value only |

**Public raw is DISABLED.** The factory rejects it before engine creation
or sending. The last row is an internal Fake experiment. A longer character
reply still undergoes character processing and can complete with `length`
or `unknown`. Increasing the limit cannot establish scenario completeness.

The [current text adapter](https://github.com/murayan1982/VoiceMystery/blob/9a2e64ff3961e9e47968060b324eed51568e35f6/bridge/text_conversation.py#L140-L161)
passes a completed string into `ProviderResult` and drops `finish_reason`
and `usage`. Before enabling a generation role, check the terminal condition
before that loss of information. Design a typed path to forward safe fields
or explicitly discard them after validation. Missing usage stays unknown.

| Future raw terminal condition | Outcome | Body eligible for app checks |
| --- | --- | --- |
| `stop`, completed lifecycle and nonblank text | `completed` | Yes |
| `stop` with empty or whitespace-only text | `failed` | No |
| `length`, even with a closing JSON brace | `failed` | No |
| `refused` | `rejected` | No |
| `content_filter` | `blocked` | No |
| Explicit interruption or reset | `interrupted` | No |
| `error`, `unknown`, incomplete or contradictory termination | `failed` | No |

Discard every ineligible body. The app owns JSON syntax, the 14 required
keys, case ID, consistency, fairness and the final game decision. Do not
repair JSON or regenerate automatically. The raw design has no FW automatic
retry or provider fallback. An SDK may retry HTTP internally.

Phase 7d exercised Fake stop, length, refusal and interrupt once each.
Only stop retained text. No service, packaged game or real adoption decision
was tested. T610-25 passed within the offline simulation and migration
documentation scope. Actual app changes and adoption remain separately
subject to approval. The proposed role split does not authorize a P1 change.

## Compare costs on equal token counts

OpenAI public documentation checked **2026-12-27 JST** by ChatGPT Web and
cross-checked for this guide. [API pricing](https://developers.openai.com/api/docs/pricing?context-length=short&latest-pricing-expanded=true)
and [model comparison](https://developers.openai.com/api/docs/models/compare?model=gpt-4o-mini)
give these illustrative Standard synchronous text rates in **USD per 1 million
tokens** for ordinary nonregional service.

| Model | Uncached input | Cached input | Billed output |
| --- | ---: | ---: | ---: |
| `gpt-4o-mini` | $0.15 | $0.075 | $0.60 |
| `gpt-6-luna` (short) | $0.10 | $0.01 | $0.50 |

Luna short context includes up to 272,000 input tokens, counting cached
input. Above that threshold long rates apply to the whole request. Check
regional rates, other tiers, Batch, background, cache writes, tools and
taxes separately. Recheck prices and the shutdown schedule before release.

For counts U (uncached input), C (cached input) and O (billed output),
use `USD = (U × input rate + C × cached rate + O × output rate) / 1,000,000`.
Both examples assume 1,000 uncached input tokens, zero
cached tokens and identical billed output counts for both models.

| Billed output | gpt-4o-mini | gpt-6-luna |
| ---: | ---: | ---: |
| 256 | $0.0003036 | $0.000228 |
| 1,000 | $0.00075 | $0.00060 |

The second example is 20% lower under those assumptions. The Luna Chat
Completions path sends `reasoning_effort=none` and `max_completion_tokens`
and omits `temperature` and `max_tokens`. The FW `max_output_tokens` limit
covers generated tokens, including possible [non-visible tokens](https://developers.openai.com/api/docs/guides/token-counting).
It cannot promise a visible reply length. [Reasoning tokens](https://developers.openai.com/api/docs/guides/reasoning)
are billed as output. Do not add them again when already counted.

Tokenization, response length, failures, SDK retries and character fallback
can change cost. Missing usage cannot establish a zero charge or a bill
ceiling. Neither quality nor latency is guaranteed. In 7e the user reported
one successful direct Luna character request. Usage, actual charges and
physical HTTP count are UNKNOWN. The $0.000228 example is arithmetic only.
Gemini, Grok and raw LIVE checks were NOT_RUN.

## Roll out and roll back together

1. Wait for official publication. Phase 8c verified a private candidate
   offline. Its ZIP hash and verification wheel cannot authenticate a release.
   Phase 9a must pin the formal build base and file list again (OBS-01).
   Publication in 9b requires separate approval.
2. Verify the official ZIP against the published SHA-256 sidecar. Stop on
   mismatch. Extract into a fresh isolated directory. Confirm version and
   import origins for FW and its packages under that one root. Reject mixed
   vendor and site-packages imports.
3. Back up the matching app, vendor tree and configuration together. Under
   separate app approval update the paths, version checks and model defaults
   above. Keep credential material private. Check the model actually selected
   for missing, blank, legacy, Luna and other-provider cases with Fakes.
4. Run offline app regression, including the independent demo and refusal
   paths. Verify the [public facade](public_facade.md) and
   [integration contract](app_integration_contract.md). The 127 root exports
   remain stable. Keep the four positional factory arguments
   `preset, character_name, provider, model` and keyword-only `project_root`.
   `TextChatResult` retains six positional fields and adds two keyword-only
   fields for eight total. Canonical text profiles use 4.1. Explicit 4.0
   restoration preserves 4.0. The FW verification environment used
   `openai==2.31.0` and `google-genai==1.70.0`.
5. Obtain separate approval for a controlled real-environment check before
   distributing an updated app. On a failed check, stop deployment and
   restore the backed-up app, vendor and configuration as one unit. Repeat
   offline checks. Rollback cannot restore provider access to a retired model.

See the [text chat migration guide](v610_text_chat_migration.md) for the
FW examples and the [task list](v610_tasklist.md) for current acceptance.
