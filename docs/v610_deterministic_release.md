# Deterministic v6.1.0 packaging

The source reports 6.1.0 and Text Chat API 4.1. The latest published release
is v6.0.0. The [candidate notes](release_notes_v6.1.0.md) describe the
unpublished changes. Public raw is DISABLED.

## 8c candidate history and inputs

The offline tools require a separately reviewed plan. Candidate mode uses
commit 213fdd82a4a31501321685cb0181588d0e3fa732 and exactly 15 modified
and six added files. Verify remote synchronization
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
Never use a candidate artifact for publication.

Run the checker with the same approved inputs and --archive instead of
--output. Use --extract only for a new external directory. The checker
compares trusted bytes, CRC, metadata, membership and sidecar before
writing any extracted file. Use a private directory controlled by the
operator. Concurrent hostile filesystem modification is outside this model.

The candidate and verification wheel belong to the historical 8c review.
Neither is a release asset. The original four-key plan and overlay tables
apply only to candidate mode. Its checks do not authorize formal packaging.

## Formal policy v1 (9a implementation)

This change addresses OBS-01 using synthetic fixtures only. Final regression
and three smoke checks still need authorization. F is unknown until 9a
acceptance synchronization. F must have exactly one parent,
`472148ded66138773de5f6a81af92b2824a110c0` (C). Only the two packaging
scripts, their package test, this document and the task list may change,
all as modifications. A different change set requires another review.
No current source digest depends on its own final bytes.

Use the trusted checkout on clean main with HEAD and origin/main at F,
the exact GitHub HTTPS origin for murayan1982/ai-character-framework and
an index matching every F entry. Independently verify the actual remote,
Git configuration, hooks, filters, replacement objects, local object
availability and index flags before use. Disable lazy fetching and replace
objects. No online remote check is performed by these tools. Only Git blobs
are read for members. There are no worktree overlays.

Both trees have 681 regular 100644 blobs. The same three exclusions remain.
The 678 members include 671 ordinary files and seven conditional files with
fixed reviewed OIDs. The named required set adds
`docs/v610_application_migration.md` to the original 22. The SHA-256 of
the headerless, Unicode code-point sorted path TAB decision LF projection is
`2c579f6efc68370cdcf4a2d5ccdead44deeb9b91a4d28208c34cb56d5b0c6e4b`.
A plan cannot change this set. Conditional inclusion still needs explicit
9b approval. No operator execution or credential access is authorized.

### Independent inputs

Use the same common CLI arguments with `--mode formal`, `--commit F`,
`--approval APPROVED_V610_FORMAL` and the additional required
`--formal-approval PATH` and `--formal-approval-sha HEX`. Obtain the
expected approval SHA-256 independently from the approver. Supply the
reviewed raw manifest digest through `--manifest-sha`. Use the exact
basename `ai-character-framework_v6.1.0.zip` for output and checking.
The four inputs must be distinct regular external files on absolute paths,
each at most 16 MiB, with no hard links, symbolic links or reparse points.
Use UTF-8 without BOM, LF including the final newline, lowercase hexadecimal
digests and unique keys. Tables are tab-separated in path order.

- Membership columns are path, mode, oid, decision, size and sha256.
  Use INCLUDE, CONDITIONAL_INCLUDE or EXCLUDE. Exclusions use a dash in
  both final columns. Other sizes are canonical decimal bytes.
- Surface columns are path, status, old_mode, old_oid, new_mode and new_oid.
  All five rows must correspond exactly to the observed C to F changes.
- FW610_FORMAL_PLAN_V1 binds both table digests, every included SHA-256,
  conditional reviews, counts, archive name, repository, branch, tag,
  version, C, F and tree. Use 64-bit Python 3.12.0 and zlib 1.2.13.
- FW610_FORMAL_APPROVAL_V1 binds those source identifiers, remote main,
  policy and manifest digests to APPROVED, a unique approval_id and
  approved_by. UTC validity starts at issued_at_utc inclusive and ends at
  expires_at_utc exclusive, in YYYY-MM-DDTHH:MM:SSZ form.

The CLI confirmation and digest comparison provide no signature or remote
authentication. An independent gate must establish approver identity,
uniqueness, validity, revocation and replacement. Someone controlling both
the record and trusted digest can self-issue. Never distribute these records.
Use a private, single-writer workspace. Identity and byte checks cannot
defeat a hostile OS or all races. Preserve conflicting outputs and incomplete
extractions for investigation. Never reuse a failed destination.

### Separate 9b decisions

1. Independently confirm F and freeze the plan and approval. Build formal
   A and B in separate locations and compare full ZIP and sidecar bytes.
2. Run the checker separately. Builder and checker share code and may
   share defects. Independently recompute every entry, attribute and digest
   from separately reviewed tables. Run regression and three smoke checks
   against the actual verified extraction.
3. Obtain separate publication approval before tagging F and creating the
   Release with exactly the ZIP and sidecar. Download and verify both again.
4. The immutable archive retains F's pre-publication state, 41/42 and latest
   published 6.0.0. Only after publication succeeds, synchronize 42/42 and
   latest published 6.1.0 in a separate commit. Never replace the ZIP or tag.
