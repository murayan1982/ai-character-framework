"""Offline v6.1.0 packaging. The CLI requires a separately approved input plan."""

from __future__ import annotations

import argparse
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


def validate_names(paths, *, template=False):
    seen = set()
    parents = {}
    for path in paths:
        require(type(path) is str and path and path == unicodedata.normalize("NFC", path))
        require(not re.search(r'[\\:<>"|?*\x00-\x1f\x7f-\x9f]', path))
        parts = path.split("/")
        for part in parts:
            key = part.casefold()
            require(part and part not in (".", "..") and not part.endswith((" ", ".")))
            require(not re.fullmatch(r"(?i)(?:con|prn|aux|nul|conin\$|conout\$|com[0-9¹²³]|lpt[0-9¹²³])(?:\..*)?", part))
            require(key not in FORBIDDEN and not key.startswith((".venv", ".env", ".tox", ".mypy_cache", ".pytest_cache", ".ruff_cache"))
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
        require((template and path == ".env.example") or PurePosixPath(path).suffix in EXTENSIONS)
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
    return subprocess.check_output(["git", "--no-optional-locks", "-C", str(root), *args],
                                   stderr=subprocess.DEVNULL)


def source_tree(root, commit):
    require(re.fullmatch("[0-9a-f]{40}", commit))
    tree = {}
    for row in git(root, "ls-tree", "-rz", commit).decode("utf-8").split("\0")[:-1]:
        metadata, name = row.split("\t", 1)
        mode, kind, oid = metadata.split()
        require(mode == "100644" and kind == "blob" and name not in tree)
        tree[name] = oid
    return tree


def approved_hashes(approved, manifest_sha, mode, commit, names):
    require(digest(approved) == manifest_sha)
    plan = json.loads(approved.decode("utf8"), object_pairs_hook=unique)
    require(type(plan) is dict and set(plan) == {"mode", "commit", "hashes", "conditional_approved"})
    require(plan["mode"] == mode and plan["commit"] == commit and plan["conditional_approved"] is True)
    hashes = plan["hashes"]
    require(type(hashes) is dict and hashes.keys() == names)
    require(all(type(v) is str and re.fullmatch("[0-9a-f]{64}", v) for v in hashes.values()))
    return hashes


def load_plan(root, mode, commit, manifest, manifest_sha, membership, surface, approval):
    """Bind the external approval digest and the exact tracked/changed path sets."""
    require(mode in ("candidate", "formal"))
    require(approval == ("APPROVED_V610_CANDIDATE" if mode == "candidate" else "APPROVED_V610_FORMAL"))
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
    require(len(entries) == len({e[0] for e in entries}) == 680)
    base = {f: oid for f, oid, _, _ in entries if oid != "-"}
    names = {f for f, _, decision, _ in entries if decision != "EXCLUDE"}
    require({f for f, _, d, _ in entries if d == "EXCLUDE"} == EXCLUDED)
    require({f for f, _, d, _ in entries if d == "CONDITIONAL_INCLUDE"} == CONDITIONAL)
    require(len(names) == 677 and REQUIRED <= names)
    hashes = approved_hashes(approved, manifest_sha, mode, commit, names)
    validate_names(names, template=True)
    modifications = {f: change for change, f, _, _ in
                     (line.split("\t") for line in changes.decode("utf8").splitlines()[1:])}
    require(len(modifications) == 21 and set(modifications) <= names)
    require(sum(kind == "M" for kind in modifications.values()) == 15)
    require({f for f, kind in modifications.items() if kind == "A"} == names - base.keys())
    tree = source_tree(root, commit)
    status = git(root, "status", "--porcelain=v1", "-z", "--untracked-files=all")
    if mode == "candidate":
        require(commit == BASE and tree == base)
        expected = {(" M " if kind == "M" else "?? ") + name for name, kind in modifications.items()}
        require(set(status.decode("utf8").split("\0")[:-1]) == expected)
        overlays = set(modifications)
    else:
        require(not status and set(tree) == names | EXCLUDED)
        require(all(tree[f] == oid for f, oid in base.items() if f not in modifications))
        overlays = set()
    return tree, hashes, overlays


def collect(root, options):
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
    parser = argparse.ArgumentParser(description=description, allow_abbrev=False)
    parser.add_argument("--mode", required=True, choices=("candidate", "formal"))
    parser.add_argument("--commit", required=True)
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--manifest-sha", required=True)
    parser.add_argument("--membership", required=True, type=Path)
    parser.add_argument("--surface", required=True, type=Path)
    parser.add_argument("--approval", required=True)
    return parser


def main():
    parser = arguments("Create an approved v6.1.0 archive outside the repository.")
    parser.add_argument("--output", required=True, type=Path)
    options = vars(parser.parse_args())
    output = options.pop("output")
    require(output.name == (CANDIDATE if options["mode"] == "candidate" else FORMAL))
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
