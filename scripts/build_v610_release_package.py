"""Offline v6.1.0 packaging. The CLI requires a separately approved input plan."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import platform
import struct
import sys
import zlib
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import subprocess
import unicodedata
import zipfile

ROOT = Path(__file__).resolve().parents[1]
BASE = "213fdd82a4a31501321685cb0181588d0e3fa732"
POLICY_SHA = "a894efda059b31c6f4a642537f2dfbda862c24f045c267bbf394ee3a2d42fbab"
SURFACE_SHA = "f7639dfd4fcaed796e515d38fe8c06adfd7487a8e3db060787f913976b22c14a"
CANDIDATE = "ai-character-framework_v6.1.0-candidate.zip"
FORMAL = "ai-character-framework_v6.1.0.zip"
STAMP = (2020, 1, 1, 0, 0, 0)
MODE = 0o100644
MAX_MEMBER = 16 * 1024**2
MAX_TOTAL = 128 * 1024**2
MAX_RATIO = 250
MAX_COUNT = 1000
MAX_ARCHIVE = 128 * 1024**2
REQUIRED = frozenset({
    ".env.example", "LICENSE.txt", "README.md", "pyproject.toml", "requirements.txt",
    "framework/__init__.py", "framework/version.py", "framework/facade.py",
    "framework/session_compatibility.py", "framework/text_chat_result.py",
    "docs/RELEASE_NOTES.md", "docs/release_notes_v6.1.0.md",
    "docs/v610_deterministic_release.md", "docs/v610_text_chat_migration.md",
    "docs/v600_root_public_api_manifest.json", "docs/public_facade.md",
    "docs/app_integration_contract.md", "docs/v610_tasklist.md",
    "scripts/build_v610_release_package.py", "scripts/check_v610_release_package.py",
    "scripts/smoke_v610_version_metadata.py", "tests/test_v610_release_package.py",
})
EXCLUDED = {".gitignore", ".vscode/settings.json", "release/ai-character-framework_v5.0.0.zip"}
FORBIDDEN = {
    ".git", ".github", ".vscode", "build", "dist", "release", "venv", "__pycache__",
    "private", "vendor", "artifacts", "evidence", "operator_evidence", "tokens",
    "credentials", "cache", "logs", "captured_audio", "approvals", "live-consumed",
}
EXTENSIONS = {".py", ".md", ".json", ".txt", ".toml", ".bat", ".ps1"}


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def require(condition: bool) -> None:
    if not condition:
        raise ValueError("package validation failed")


def unique(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result)
        result[key] = value
    return result


HISTORIC_TOOLS = frozenset({
    "scripts/operator_v540_openai_private_real_provider_acceptance.py",
    "scripts/operator_v550_vtube_studio_real_motion_acceptance.py",
    "scripts/operator_v550_vtube_studio_token_bootstrap.py",
    "scripts/operator_v600_github_release.py",
    "scripts/operator_v600_real_runtime_acceptance.py",
    "scripts/smoke_v540_openai_private_real_provider_operator_acceptance.py",
    "scripts/verify_v540_openai_private_real_provider_evidence.py",
    "scripts/verify_v550_vtube_studio_private_evidence.py",
    "scripts/verify_v600_real_runtime_private_evidence.py",
})
CONDITIONAL = frozenset({".env.example", "config/secrets.py"} | {p for p in HISTORIC_TOOLS if "/operator_" in p})


def validate_names(paths, *, template=False, exclusions=False):
    seen = set()
    parents = {}
    for path in paths:
        require(type(path) is str and path and path == unicodedata.normalize("NFC", path))
        require(not re.search(r'[\\:<>"|?*\x00-\x1f\x7f-\x9f]', path))
        excluded = exclusions and path in EXCLUDED
        parts = path.split("/")
        for part in parts:
            key = part.casefold()
            require(part and part not in (".", "..") and not part.endswith((" ", ".")))
            require(not re.fullmatch(r"(?i)(?:con|prn|aux|nul|conin\$|conout\$|com[0-9¹²³]|lpt[0-9¹²³])(?:\..*)?", part))
            require(excluded or key not in FORBIDDEN and not key.startswith((".venv", ".env", ".tox", ".mypy_cache", ".pytest_cache", ".ruff_cache"))
                    or (template and path == ".env.example" and len(parts) == 1))
            require(not key.endswith((".egg-info", "_credentials.json", "_evidence.json", "_private_config.json",
                                      "_secret.json", "_token.json", ".log", ".pyc")))
        folded = path.casefold()
        require(not any(unicodedata.category(c) in {"Cc", "Cf", "Cs"} for c in path))
        require(not any(re.search(r"(^|[._-])(private|credential|secret|token|key|evidence|approval)([._-]|$)", p.casefold()) for p in parts[:-1]))
        require(folded not in seen and folded not in parents)
        for i in range(1, len(parts)):
            prefix = "/".join(parts[:i])
            require(prefix.casefold() not in seen)
            require(parents.setdefault(prefix.casefold(), prefix) == prefix)
        seen.add(folded)
        name = parts[-1].casefold()
        require(excluded or (template and path == ".env.example") or PurePosixPath(path).suffix in EXTENSIONS)
        require(not re.search(r"(^|[._-])(key|token|credential|secret|password|private|approval|consumed|evidence)([._-]|$)", name)
                or (template and path in HISTORIC_TOOLS | {"config/secrets.py", "examples/app_voice_input_missing_credentials.py", "docs/v540_openai_private_real_provider_operator_acceptance.md"}))
    require(0 < len(seen) <= MAX_COUNT)


def audit_file(path: Path, *, directory=False):
    info = path.lstat()
    require(not getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)
    require(stat.S_ISDIR(info.st_mode) if directory else stat.S_ISREG(info.st_mode))
    return info


def read_regular(path: Path, *, limit=MAX_MEMBER) -> bytes:
    for parent in reversed(path.parents):
        audit_file(parent, directory=True)
    first = audit_file(path)
    require(first.st_size <= limit)
    data = path.read_bytes()
    second = audit_file(path)
    require((first.st_dev, first.st_ino, first.st_mtime_ns, first.st_size) ==
            (second.st_dev, second.st_ino, second.st_mtime_ns, second.st_size))
    require(len(data) == first.st_size)
    return data


def validate_bytes(data, hashes, *, required=(), template=False):
    validate_names(data, template=template)
    require(set(data) == set(hashes) and set(required) <= set(data))
    total = 0
    for name, content in data.items():
        require(type(content) is bytes and len(content) <= MAX_MEMBER)
        require(digest(content) == hashes[name])
        total += len(content)
    require(total <= MAX_TOTAL)


def archive_bytes(data, hashes, *, required=(), template=False):
    """Pure byte generation, shared by the approved path and small fixtures."""
    validate_bytes(data, hashes, required=required, template=template)
    result = io.BytesIO()
    with zipfile.ZipFile(result, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for name in sorted(data):
            info = zipfile.ZipInfo(name, STAMP)
            info.create_system = 3
            info.external_attr = MODE << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, data[name], compresslevel=9)
    raw = result.getvalue()
    require(len(raw) <= MAX_ARCHIVE)
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        for entry in archive.infolist():
            require(entry.file_size <= MAX_RATIO * max(1, entry.compress_size))
    return raw


def sidecar(raw, name):
    return f"{digest(raw)}  {name}\n".encode("ascii")


def external(path: Path, root: Path):
    require(path.is_absolute() and path == path.resolve() and not path.is_relative_to(root))
    for parent in path.parents:
        audit_file(parent, directory=True)


def write_pair(output, raw, root):
    external(output, root)
    checksum = output.with_name(output.name + ".sha256")
    require(not output.exists() and not checksum.exists())
    created = []
    try:
        for path, data in ((output, raw), (checksum, sidecar(raw, output.name))):
            with path.open("xb") as stream:
                created.append(path)
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
    except BaseException:
        for path in reversed(created):
            path.unlink()
        raise

def git(root, *args):
    return subprocess.check_output(["git", "--no-optional-locks", "--no-lazy-fetch",
                                    "--no-replace-objects", "-C", str(root), *args],
                                   stderr=subprocess.DEVNULL)


def source_tree(root, commit):
    require(re.fullmatch("[0-9a-f]{40}", commit))
    tree = {}
    rows = git(root, "ls-tree", "-rz", commit).decode("utf-8").split("\0")
    require(rows.pop() == "")
    for row in rows:
        metadata, name = row.split("\t", 1)
        mode, kind, oid = metadata.split()
        require(mode == "100644" and kind == "blob" and name not in tree)
        require(re.fullmatch("[0-9a-f]{40}", oid))
        tree[name] = oid
    return tree


def approved_hashes(approved, manifest_sha, mode, commit, names):
    require(mode == "candidate")
    require(digest(approved) == manifest_sha)
    plan = json.loads(approved.decode("utf8"), object_pairs_hook=unique)
    require(type(plan) is dict and set(plan) == {"mode", "commit", "hashes", "conditional_approved"})
    require(plan["mode"] == mode and plan["commit"] == commit and plan["conditional_approved"] is True)
    hashes = plan["hashes"]
    require(type(hashes) is dict and hashes.keys() == names)
    require(all(type(v) is str and re.fullmatch("[0-9a-f]{64}", v) for v in hashes.values()))
    return hashes


FORMAL_BASE = "472148ded66138773de5f6a81af92b2824a110c0"
FORMAL_POLICY = "2c579f6efc68370cdcf4a2d5ccdead44deeb9b91a4d28208c34cb56d5b0c6e4b"
REPOSITORY = "murayan1982/ai-character-framework"
REQUIRED_FORMAL = REQUIRED | {"docs/v610_application_migration.md"}
FORMAL_CHANGES = {
    "scripts/build_v610_release_package.py", "scripts/check_v610_release_package.py",
    "tests/test_v610_release_package.py", "docs/v610_deterministic_release.md",
    "docs/v610_tasklist.md",
}
REVIEWS = {
    ".env.example": "bf3244ffc98428a063b9f7a23d4cb82fc985c315",
    "config/secrets.py": "f7fb514fbf99691a6338935fe2eab866f5f520fb",
    "scripts/operator_v540_openai_private_real_provider_acceptance.py": "f0a6b588e4f43fe2327664d88dd1140fc2aa4124",
    "scripts/operator_v550_vtube_studio_real_motion_acceptance.py": "7d91cab19b76d2a206c45b99a2d37e5b1f119932",
    "scripts/operator_v550_vtube_studio_token_bootstrap.py": "1e86d5701a357fe5d3debe611622ae63df47832b",
    "scripts/operator_v600_github_release.py": "09b4bcd92e8205d44713f0093ac07a43cc1adbd6",
    "scripts/operator_v600_real_runtime_acceptance.py": "cbf218c7aef3efee5a38d8e9c328a167fad3b235",
}
FORMAL_COUNTS = (681, 678, 3, 7)
CANDIDATE_COUNTS = (680, 677, 21, 15)


def identity(path):
    external(path, ROOT)
    require(":" not in str(path)[len(path.anchor):])
    info = audit_file(path)
    require(info.st_nlink == 1 and info.st_ino)
    return info.st_dev, info.st_ino, info.st_mtime_ns, info.st_size


def strict_read(path, limit):
    before = identity(path)
    require(before[-1] <= limit)
    with path.open("rb") as stream:
        data = stream.read(limit + 1)
    require(len(data) == before[-1] and before == identity(path))
    return data, before


def strict_json(raw):
    require(raw.endswith(b"\n") and b"\r" not in raw)

    def invalid(_):
        raise ValueError("invalid number")

    obj = json.loads(raw.decode("utf8"), object_pairs_hook=unique,
                     parse_constant=invalid, parse_float=invalid)
    require(type(obj) is dict)
    return obj


def now():
    return datetime.now(timezone.utc)


def timestamp(value):
    require(type(value) is str and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", value))
    return datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def authorize(record, binding, manifest_sha):
    fields = {}
    for key in ("approval_id", "approved_by"):
        value = record.get(key)
        require(type(value) is str and value and value == value.strip() and value.isprintable())
        fields[key] = value
    for key in ("issued_at_utc", "expires_at_utc"):
        fields[key] = record.get(key)
    require(timestamp(fields["issued_at_utc"]) <= now() < timestamp(fields["expires_at_utc"]))
    require(record == dict(binding, **fields, schema="FW610_FORMAL_APPROVAL_V1", decision="APPROVED",
                           remote_main=binding["commit"], manifest_sha256=manifest_sha,
                           policy_sha256=FORMAL_POLICY))


def formal_tree(root, commit, tree_id):
    def expect(value, *args):
        require(git(root, *args) == (value + "\n").encode())

    expect(root.as_posix(), "rev-parse", "--show-toplevel")
    expect("main", "branch", "--show-current")
    expect(f"https://github.com/{REPOSITORY}.git", "remote", "get-url", "--all", "origin")
    for ref in ("HEAD", "refs/remotes/origin/main"):
        expect(commit, "rev-parse", ref)
    expect(tree_id, "rev-parse", commit + "^{tree}")
    expect(commit + " " + FORMAL_BASE, "rev-list", "--parents", "-n", "1", commit)
    require(not git(root, "status", "--porcelain=v1", "-z", "--untracked-files=all"))
    require(not git(root, "diff", "--cached", "--name-only"))
    old = source_tree(root, FORMAL_BASE)
    tree = source_tree(root, commit)
    require(old.keys() == tree.keys() and {p for p in tree if tree[p] != old[p]} == FORMAL_CHANGES)
    require(FORMAL_CHANGES.isdisjoint(EXCLUDED | CONDITIONAL))
    index = "".join(f"100644 {tree[p]} 0\t{p}\0" for p in sorted(tree))
    require(git(root, "ls-files", "--stage", "-z") == index.encode())
    return old, tree


def formal_tables(old, tree, membership, surface, hashes):
    included = tree.keys() - EXCLUDED
    require(EXCLUDED <= tree.keys() and REQUIRED_FORMAL <= included and CONDITIONAL <= included)
    require((len(tree), len(included), len(EXCLUDED), len(CONDITIONAL)) == FORMAL_COUNTS)
    require({p: tree[p] for p in CONDITIONAL} == REVIEWS)
    validate_names(tree, template=True, exclusions=True)
    require(type(hashes) is dict and hashes.keys() == included)
    changes = "path\tstatus\told_mode\told_oid\tnew_mode\tnew_oid\n"
    for p in sorted(FORMAL_CHANGES):
        changes += f"{p}\tM\t100644\t{old[p]}\t100644\t{tree[p]}\n"
    require(surface == changes.encode())

    lines = membership.decode("utf8").split("\n")
    require(lines.pop() == "" and lines.pop(0) == "path\tmode\toid\tdecision\tsize\tsha256")
    decisions = []
    sizes = {}
    for p, line in zip(sorted(tree), lines, strict=True):
        decision = ("EXCLUDE" if p in EXCLUDED else
                    "CONDITIONAL_INCLUDE" if p in CONDITIONAL else "INCLUDE")
        decisions.append(f"{p}\t{decision}\n")
        name, mode, oid, kind, size, sha = line.split("\t")
        require((name, mode, oid, kind) == (p, "100644", tree[p], decision))
        if p in EXCLUDED:
            require(size == sha == "-")
        else:
            require(re.fullmatch("[0-9a-f]{64}", sha) and sha == hashes[p])
            require(re.fullmatch("0|[1-9][0-9]{0,7}", size) and int(size) <= MAX_MEMBER)
            sizes[p] = int(size)
    require(digest("".join(decisions).encode()) == FORMAL_POLICY)
    require(sum(sizes.values()) <= MAX_TOTAL)
    return sizes


def formal_plan(root, mode, commit, manifest, manifest_sha, membership, surface, approval,
                formal_approval=None, formal_approval_sha=None):
    require(root == ROOT and mode == "formal" and approval == "APPROVED_V610_FORMAL")
    require(formal_approval and formal_approval_sha and re.fullmatch("[0-9a-f]{40}", commit))
    paths = (manifest, formal_approval, membership, surface)
    require(len(set(paths)) == 4)
    inputs = [strict_read(p, MAX_MEMBER) for p in paths]
    require(len({key[:2] for _, key in inputs}) == 4)
    raw, authorization, members, changes = (item[0] for item in inputs)
    require(digest(raw) == manifest_sha and digest(authorization) == formal_approval_sha)
    plan = strict_json(raw)
    tree_id = plan.get("tree")
    require(type(tree_id) is str and re.fullmatch("[0-9a-f]{40}", tree_id))
    binding = dict(repository=REPOSITORY, branch="main", tag="v6.1.0", source_version="6.1.0",
                   base_commit=FORMAL_BASE, commit=commit, tree=tree_id)
    authorize(strict_json(authorization), binding, manifest_sha)
    hashes = plan.get("hashes")
    count, included, excluded, conditional = FORMAL_COUNTS
    require(all(type(plan.get(k)) is int for k in
                ("path_count", "included_count", "excluded_count", "conditional_count", "python_bits")))
    require(plan == dict(binding, schema="FW610_FORMAL_PLAN_V1", mode="formal", archive=FORMAL,
                         path_count=count, included_count=included, excluded_count=excluded,
                         conditional_count=conditional, hashes=hashes, conditional_reviews=REVIEWS,
                         membership_sha256=digest(members), surface_sha256=digest(changes),
                         python="3.12.0", python_bits=64, zlib="1.2.13"))
    require(platform.python_version() == plan["python"] and struct.calcsize("P") * 8 == plan["python_bits"]
            and zlib.ZLIB_RUNTIME_VERSION == plan["zlib"])
    old, tree = formal_tree(root, commit, tree_id)
    sizes = formal_tables(old, tree, members, changes, hashes)
    return tree, hashes, sizes, tuple(key for _, key in inputs)


def formal_collect(root, options, baseline):
    tree, hashes, sizes, _ = baseline
    for name, size in sizes.items():
        require(git(root, "cat-file", "-s", tree[name]) == f"{size}\n".encode())
    data = {}
    for name, size in sizes.items():
        blob = git(root, "cat-file", "blob", tree[name])
        require(len(blob) == size and hashlib.sha1(f"blob {size}\0".encode() + blob).hexdigest() == tree[name])
        data[name] = blob
    validate_bytes(data, hashes, required=REQUIRED_FORMAL, template=True)
    require(formal_plan(root, **options) == baseline)
    return data, hashes


def new_path(path):
    external(path, ROOT)
    require(not os.path.lexists(path) and ":" not in str(path)[len(path.anchor):])


def write_new(path, value, created):
    new_path(path)
    with path.open("xb") as stream:
        key = identity(path)[:2]
        created[path] = key
        require(stream.write(value) == len(value))
        stream.flush()
        os.fsync(stream.fileno())
    actual, info = strict_read(path, len(value))
    require(actual == value and info[:2] == key)
    return info


def formal_build(output, options):
    require(output.name == FORMAL)
    checksum = output.with_name(FORMAL + ".sha256")
    new_path(output)
    new_path(checksum)
    baseline = formal_plan(ROOT, **options)
    data, hashes = formal_collect(ROOT, options, baseline)
    raw = archive_bytes(data, hashes, required=REQUIRED_FORMAL, template=True)
    require(formal_plan(ROOT, **options) == baseline)
    require(formal_collect(ROOT, options, baseline) == (data, hashes))
    created = {}
    pair = {output: raw, checksum: sidecar(raw, FORMAL)}
    try:
        identities = {p: write_new(p, value, created) for p, value in pair.items()}
        for p, value in pair.items():
            require(strict_read(p, len(value)) == (value, identities[p]))
        require(formal_plan(ROOT, **options) == baseline)
    except BaseException:
        # Preserve evidence when a path was replaced or a competing writer appeared.
        if all(identity(p)[:2] == key for p, key in created.items()) and all(
                p in created or not os.path.lexists(p) for p in pair):
            for p, key in reversed(created.items()):
                require(identity(p)[:2] == key)
                p.unlink()
        raise
    return data, raw


class PackageParser(argparse.ArgumentParser):
    def error(self, message):
        raise SystemExit("Package rejected")

    def parse_args(self, args=None, namespace=None):
        argv = sys.argv[1:] if args is None else args
        parsed = super().parse_args(argv, namespace)
        keys = [arg.split("=", 1)[0] for arg in argv if arg.startswith("--")]
        if parsed.mode == "formal":
            if not parsed.formal_approval or not parsed.formal_approval_sha or len(keys) != len(set(keys)):
                self.error("")
        elif parsed.formal_approval is not None or parsed.formal_approval_sha is not None or keys.count("--mode") != 1:
            self.error("")
        return parsed


def load_plan(root, mode, commit, manifest, manifest_sha, membership, surface, approval,
              formal_approval=None, formal_approval_sha=None):
    if mode == "formal":
        tree, hashes, _, _ = formal_plan(root, mode, commit, manifest, manifest_sha, membership,
                                        surface, approval, formal_approval, formal_approval_sha)
        return tree, hashes, set()
    require(mode == "candidate" and approval == "APPROVED_V610_CANDIDATE")
    require(formal_approval is None and formal_approval_sha is None)
    count, included, changed, modified = CANDIDATE_COUNTS
    require(git(root, "rev-parse", "--show-toplevel").decode().strip().replace("\\", "/") == root.as_posix())
    require(git(root, "rev-parse", "HEAD").decode().strip() == commit)
    require(git(root, "branch", "--show-current").strip() == b"main")
    require(git(root, "rev-parse", "origin/main").decode().strip() == commit)
    require(not git(root, "diff", "--cached", "--name-only"))
    for location in (manifest, membership, surface):
        external(location, root)
    approved = read_regular(manifest)
    policy, changes = read_regular(membership), read_regular(surface)
    require(digest(policy) == POLICY_SHA and digest(changes) == SURFACE_SHA)
    entries = [line.split("\t") for line in policy.decode("utf8").splitlines()[1:]]
    require(len(entries) == len({e[0] for e in entries}) == count)
    base = {f: oid for f, oid, _, _ in entries if oid != "-"}
    names = {f for f, _, decision, _ in entries if decision != "EXCLUDE"}
    require({f for f, _, d, _ in entries if d == "EXCLUDE"} == EXCLUDED)
    require({f for f, _, d, _ in entries if d == "CONDITIONAL_INCLUDE"} == CONDITIONAL)
    require(len(names) == included and REQUIRED <= names)
    hashes = approved_hashes(approved, manifest_sha, mode, commit, names)
    validate_names(names, template=True)
    modifications = {f: change for change, f, _, _ in
                     (line.split("\t") for line in changes.decode("utf8").splitlines()[1:])}
    require(len(modifications) == changed and set(modifications) <= names)
    require(sum(kind == "M" for kind in modifications.values()) == modified)
    require({f for f, kind in modifications.items() if kind == "A"} == names - base.keys())
    tree = source_tree(root, commit)
    status = git(root, "status", "--porcelain=v1", "-z", "--untracked-files=all")
    require(commit == BASE and tree == base)
    expected = {(" M " if kind == "M" else "?? ") + name for name, kind in modifications.items()}
    require(set(status.decode("utf8").split("\0")[:-1]) == expected)
    return tree, hashes, set(modifications)


def collect(root, options):
    if options["mode"] == "formal":
        return formal_collect(root, options, formal_plan(root, **options))
    tree, hashes, overlays = load_plan(root, **options)
    data = {}
    for f in sorted(hashes):
        if f in overlays:
            data[f] = read_regular(root / f)
        else:
            oid = tree[f]
            data[f] = git(root, "cat-file", "blob", oid)
            value = data[f]
            require(hashlib.sha1(b"blob " + str(len(value)).encode() + b"\0" + value).hexdigest() == oid)
    validate_bytes(data, hashes, required=REQUIRED, template=True)
    require(load_plan(root, **options) == (tree, hashes, overlays))
    require(all(read_regular(root / f) == data[f] for f in overlays))
    return data, hashes


def arguments(description):
    parser = PackageParser(description=description, allow_abbrev=False)
    parser.add_argument("--mode", required=True, choices=("candidate", "formal"))
    parser.add_argument("--commit", required=True)
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--manifest-sha", required=True)
    parser.add_argument("--membership", required=True, type=Path)
    parser.add_argument("--surface", required=True, type=Path)
    parser.add_argument("--approval", required=True)
    parser.add_argument("--formal-approval", type=Path)
    parser.add_argument("--formal-approval-sha")
    return parser


def main():
    parser = arguments("Create an approved v6.1.0 archive outside the repository.")
    parser.add_argument("--output", required=True, type=Path)
    options = vars(parser.parse_args())
    output = options.pop("output")
    if options["mode"] == "formal":
        require(output.name == FORMAL)
        data, raw = formal_build(output, options)
    else:
        require(output.name == CANDIDATE)
        external(output, ROOT)
        data, hashes = collect(ROOT, options)
        raw = archive_bytes(data, hashes, required=REQUIRED, template=True)
        require(collect(ROOT, options) == (data, hashes))
        write_pair(output, raw, ROOT)
    print("Package written", len(data), digest(raw))


if __name__ == "__main__":
    try:
        main()
    except Exception:
        raise SystemExit("Package rejected") from None
