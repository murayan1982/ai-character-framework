# v6.1.0 candidate release notes

This unpublished candidate reports source version 6.1.0 and Text Chat API 4.1.
The latest published release remains v6.0.0. Phase 8 is in progress at 2/4,
with 38 of 42 tasks accepted. T610-25 remains partial.

Character sessions keep the original four positional arguments and default
1,000-token limit. Direct provider defaults and explicit output limits are
documented in the [public facade](public_facade.md). TextChatResult keeps its
six positional fields and adds keyword-only finish_reason and usage. The
[app integration contract](app_integration_contract.md) describes the
eight-field result and the unchanged 18-field session information.

New text compatibility profiles use 4.1. Restoring an explicit 4.0 text
profile preserves 4.0. Other text versions are rejected. Other session kinds
and the 127 root exports retain their existing contracts.

Public raw remains DISABLED. The future raw example in the
[migration guide](v610_text_chat_migration.md) is NOT_RUN on the public
factory. Character long-form generation remains subject to character processing.

The accepted single Luna character observation covered one direct request.
Usage, actual charges and physical HTTP count are UNKNOWN. Gemini, Grok and
raw live checks were NOT_RUN. This observation cannot establish maximum
output length, cost or behavior for other requests.

See the [candidate package plan](v610_deterministic_release.md). Actual
candidate packaging, isolated archive verification and publication remain
separate approval steps.
