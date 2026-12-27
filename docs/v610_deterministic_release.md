# Deterministic v6.1.0 candidate packaging

The source reports 6.1.0 and Text Chat API 4.1. The latest published release
is v6.0.0. The [candidate notes](release_notes_v6.1.0.md) describe the
unpublished changes. Public raw is DISABLED.

## Inputs and authorization

The offline tools require a separately reviewed plan. Candidate mode uses
commit 213fdd82a4a31501321685cb0181588d0e3fa732 and exactly 15 modified
and six added files. Formal mode requires a separately approved clean main
at origin/main and reads committed blobs only. Verify remote synchronization
and the release decision separately. Neither tool publishes or creates tags.

Keep the approved membership and surface TSV files outside the repository.
Supply their exact reviewed bytes and an external UTF-8 JSON plan containing
mode, commit, conditional_approved (true) and hashes (a mapping from every
included path to its exact lowercase SHA-256). Supply the independently
approved plan digest. The approval argument is an explicit operator
confirmation, not a signature or an authorization service.

The fixed set has 680 paths. Exclude .gitignore, .vscode/settings.json and
release/ai-character-framework_v5.0.0.zip. All 677 members are required by
the approved allow-list. The seven conditional entries require static review
of their committed blobs. They include the root environment template,
the configuration loader and five historical operator scripts. The
runtime acceptance test depends on one operator. These scripts are retained
as historical sources and must not be used to publish this candidate.

## Safety and verification

Reject unknown or changed paths, unsafe names, duplicate or conflicting
members, private data, credentials, logs, build outputs, environments and
review artifacts. Only the approved template and named historical source
exceptions can bypass the matching name rules. Review content separately.
Git blob bytes preserve the committed form. Approved candidate overlays use
exact working bytes, including line endings. A different commit or revised
approval requires another review.

Entries are sorted by path, dated 2020-01-01 00:00:00, with Unix mode
100644 and DEFLATE level 9. Use the same Python and zlib versions for
byte comparisons. Limits are 1,000 entries, 16 MiB per member, 128 MiB
total, 128 MiB archive and a 250:1 compression ratio. The ASCII sidecar
contains the lowercase digest, two spaces, basename and LF.

After separate approval, use the builder with explicit --mode, --commit,
--manifest, --manifest-sha, --membership, --surface, --approval and
--output. Use a new absolute external output path. Candidate mode uses
APPROVED_V610_CANDIDATE and ai-character-framework_v6.1.0-candidate.zip.
Formal mode uses APPROVED_V610_FORMAL and ai-character-framework_v6.1.0.zip.
Never use a candidate artifact for publication.

Run the checker with the same approved inputs and --archive instead of
--output. Use --extract only for a new external directory. The checker
compares trusted bytes, CRC, metadata, membership and sidecar before
writing any extracted file. Use a private directory controlled by the
operator. Concurrent hostile filesystem modification is outside this model.

The next stage must compare two independent builds, verify every member,
and run isolated import, version, metadata, smoke and regression checks.
Only synthetic fixtures are authorized at implementation time. The actual
candidate, wheel metadata and extracted package are unverified. Formal
release review and public operations require separate decisions.
