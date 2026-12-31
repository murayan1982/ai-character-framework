"""FW v6.2.0 offline packaging. Inputs and approvals must be independently pinned."""
from __future__ import annotations

import argparse
import hashlib
import io
import json
from pathlib import Path
import re
import stat
import sys
import unicodedata
import zipfile
import zlib

from smoke_v620_version_metadata import check_metadata

ENV_TEMPLATE_SHA256 = "fa97c87d4f8ee34cea958c6123824aa90979e6506b1bf38641b43ec789302e86"
CANDIDATE = "ai-character-framework_v6.2.0-candidate.zip"
FORMAL = "ai-character-framework_v6.2.0.zip"
NAMES = {"candidate": CANDIDATE, "formal": FORMAL}
STAMP = (2020, 1, 1, 0, 0, 0)
MODE = 0o100644
MAX_FILE = 16 * 1024**2
MAX_TOTAL = 128 * 1024**2
MAX_COUNT = 1000
MAX_RATIO = 250
REQUIRED = frozenset({
    ".env.example", "LICENSE.txt", "README.md", "pyproject.toml", "requirements.txt",
    "framework/__init__.py", "framework/version.py", "framework/facade.py",
    "framework/_structured_schema.py", "framework/_structured_text.py",
    "framework/text_generation_settings.py", "framework/session_compatibility.py",
    "llm/factory.py", "llm/openai_engine.py", "tests/test_structured_output.py",
    "docs/app_integration_contract.md",
    "framework/audio/voice_output.py", "framework/audio/_artifact_access.py",
    "docs/public_facade.md", "docs/voice_output_artifact_result_contract.md",
    "docs/v600_root_public_api_manifest.json", "scripts/build_v620_release_package.py",
    "scripts/check_v620_release_package.py", "scripts/smoke_v620_version_metadata.py",
    "tests/test_v620_release_package.py",
})
HISTORICAL = frozenset({
    "config/secrets.py", "docs/v540_openai_private_real_provider_operator_acceptance.md",
    "examples/app_voice_input_missing_credentials.py",
    "scripts/operator_v540_openai_private_real_provider_acceptance.py",
    "scripts/operator_v550_vtube_studio_real_motion_acceptance.py",
    "scripts/operator_v550_vtube_studio_token_bootstrap.py",
    "scripts/operator_v600_github_release.py", "scripts/operator_v600_real_runtime_acceptance.py",
    "scripts/smoke_v540_openai_private_real_provider_operator_acceptance.py",
    "scripts/verify_v540_openai_private_real_provider_evidence.py",
    "scripts/verify_v550_vtube_studio_private_evidence.py",
    "scripts/verify_v600_real_runtime_private_evidence.py",
})
EXCLUDED = frozenset({
    "docs/v611_tasklist.md", "docs/v611_roadmap.md",
    "docs/v620_requirements.md", "docs/v620_roadmap.md", "docs/v620_tasklist.md",
})
FORBIDDEN = frozenset({"temp", "tmp", "voicemystery", "venvs", "venv", "dist", "build", "release", "private", "vendor", "logs",
                       "tokens", "credentials", "cache", "evidence", "artifacts", "approvals",
                       "captured_audio", "__pycache__", "operator_evidence", "live-consumed"})
EXTENSIONS = (".py", ".md", ".json", ".txt", ".toml", ".bat", ".ps1")
TOOLS = sorted(n for n in REQUIRED if n.startswith(("scripts/", "tests/")))

def require(condition, reason):
    if not condition:
        raise ValueError(reason)

def sha(data):
    return hashlib.sha256(data).hexdigest()

def canonical(obj):
    return (json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode()

def decode(raw):
    obj = json.loads(raw.decode("utf8"))
    require(type(obj) is dict and canonical(obj) == raw, "noncanonical JSON")
    return obj

def validate_name(name):
    require(type(name) is str and name == unicodedata.normalize("NFC", name), "invalid path")
    if name == ".env.example":
        return
    require(name.endswith(EXTENSIONS) and name.casefold() not in EXCLUDED, "excluded path")
    for part in name.split("/"):
        key = part.casefold()
        require(part and not part.startswith(".") and not part.endswith((" ", ".")), "unsafe path")
        require(not re.search(r'[\\:*?"<>|\x00-\x1f\x7f-\x9f]', part), "unsafe characters")
        require(not any(unicodedata.category(c) in {"Cc","Cf","Cs"} for c in part), "unsafe Unicode")
        require(not re.fullmatch(r"(?i)(con|prn|aux|nul|conin\$|conout\$|com[0-9\u00b9\u00b2\u00b3]|lpt[0-9\u00b9\u00b2\u00b3])(?:\..*)?",part), "reserved path")
        require(key not in FORBIDDEN, "excluded folder")
        require(not re.search(r"(^|[._-])(voicemystery|venv|tmp|temp|logs?|trial|live-api)([._-]|$)", key),
                "excluded development path")
        if name not in HISTORICAL:
            require(not re.search(r"(^|[._-])(keys?|tokens?|credentials?|secrets?|passwords?|private|approvals?|consumed|evidence)([._-]|$)",key), "sensitive path")

def regular(path, directory=False):
    s = path.lstat()
    require(not getattr(s, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT, "reparse point")
    if directory:
        require(stat.S_ISDIR(s.st_mode), "not directory")
    else:
        require(stat.S_ISREG(s.st_mode) and s.st_nlink == 1, "nonregular or linked file")
    return s

def read_file(path, limit=MAX_FILE):
    for folder in reversed(path.parents):
        regular(folder, True)
    s = regular(path)
    require(s.st_size <= limit, "input too large")
    data = path.read_bytes()
    after = regular(path)
    require((s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns)==(after.st_dev,after.st_ino,after.st_size,after.st_mtime_ns)
            and len(data)==s.st_size, "input changed")
    return data

def collect(root):
    require(root.is_absolute() and root.resolve()==root, "noncanonical root")
    regular(root, True)
    data = {}
    for path in sorted(root.rglob("*")):
        if path.is_dir():
            regular(path, True)
            continue
        name = path.relative_to(root).as_posix()
        validate_name(name)
        data[name] = read_file(path)
        require(len(data) <= MAX_COUNT, "too many inputs")
    return data

def environment():
    return {"python":sys.version.split()[0], "zlib":zlib.ZLIB_RUNTIME_VERSION,
            "platform":sys.platform, "bits":64 if sys.maxsize>2**32 else 32,
            "compression":"deflate-9", "timestamp":"2020-01-01T00:00:00", "mode":"100644"}

def entry(data):
    return {"kind":"file", "mode":"100644", "bytes":len(data), "sha256":sha(data)}

def validate(data, manifest_raw, approval_raw, manifest_sha, approval_sha, mode):
    require(mode in NAMES and sha(manifest_raw)==manifest_sha, "manifest digest")
    require(sha(approval_raw)==approval_sha, "approval digest")
    manifest = decode(manifest_raw)
    approval = decode(approval_raw)
    require(set(manifest)=={"schema","commit","tree","environment","files","reviewed","dependency_sha256"}, "manifest fields")
    require(manifest["schema"]=="FW620_INPUT_V1" and manifest["environment"]==environment(), "manifest policy")
    for name in ("commit","tree"):
        require(re.fullmatch("[0-9a-f]{40}",manifest[name]), "invalid source identity")
    expected={"schema":"FW620_APPROVAL_V1", "mode":mode, "name":NAMES[mode],
              "commit":manifest["commit"], "tree":manifest["tree"], "manifest_sha256":manifest_sha,
              "decision":"APPROVED", "version":"6.2.0"}
    require(approval==expected, "approval binding")
    rows=manifest["files"]
    require(type(rows) is dict and REQUIRED <= set(rows), "required input missing")
    require(set(rows)==set(data) and len(rows)<=MAX_COUNT, "input membership")
    require(manifest["reviewed"]==sorted(set(rows)&(HISTORICAL|{".env.example"})), "conditional review")
    folded_names = {name.casefold() for name in rows}
    require(len(folded_names) == len(rows), "case collision")
    for name, raw in data.items():
        validate_name(name)
        require(type(raw) is bytes and len(raw)<=MAX_FILE and rows[name]==entry(raw), "file digest or metadata")
        parts = name.casefold().split("/")
        require(not any("/".join(parts[:i]) in folded_names for i in range(1, len(parts))),
                "prefix collision")
    require(sum(map(len,data.values()))<=MAX_TOTAL,"total bytes")
    require(manifest["dependency_sha256"]==sha(data["requirements.txt"]), "dependency lock")
    require(sha(data[".env.example"]) == ENV_TEMPLATE_SHA256, "environment template mismatch")
    check_metadata(data)
    return manifest

def pack(data):
    obj=io.BytesIO()
    with zipfile.ZipFile(obj,"w",compression=zipfile.ZIP_DEFLATED,compresslevel=9) as z:
        for name in sorted(data):
            info=zipfile.ZipInfo(name,STAMP)
            info.create_system=3
            info.external_attr=MODE<<16
            info.compress_type=zipfile.ZIP_DEFLATED
            z.writestr(info,data[name],compresslevel=9)
    raw=obj.getvalue()
    require(len(raw)<=MAX_TOTAL,"archive size")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        require(all(i.file_size<=MAX_RATIO*max(1,i.compress_size) for i in z.infolist()),"ratio")
    return raw

def sidecar(raw,name):
    return (sha(raw)+"  "+name+"\n").encode("ascii")

def arguments():
    parser=argparse.ArgumentParser()
    for name in ("root","manifest","approval","archive"):
        parser.add_argument("--"+name,type=Path,required=True)
    for name in ("manifest-sha","approval-sha"):
        parser.add_argument("--"+name,required=True)
    parser.add_argument("--mode",choices=sorted(NAMES),required=True)
    return parser.parse_args()

def load(args):
    paths=(args.root,args.manifest,args.approval,args.archive)
    require(all(p.is_absolute() and p.resolve()==p for p in paths),"canonical paths required")
    require(len(set(paths))==len(paths) and all(not p.is_relative_to(args.root) for p in paths[1:]),"external inputs required")
    require(args.archive.name==NAMES[args.mode],"archive name")
    for p in (args.root,*args.root.parents,args.archive.parent,*args.archive.parent.parents):
        regular(p,True)
    data=collect(args.root)
    manifest=validate(data,read_file(args.manifest),read_file(args.approval),
                      args.manifest_sha,args.approval_sha,args.mode)
    for name in TOOLS:
        require(data[name]==read_file(Path(__file__).resolve().parents[1]/name), "tool mismatch")
    return data,manifest

def main():
    args=arguments()
    data,_=load(args)
    raw=pack(data)
    side=args.archive.with_name(args.archive.name+".sha256")
    require(not args.archive.exists() and not side.exists(),"output exists")
    with args.archive.open("xb") as stream:
        stream.write(raw)
    with side.open("xb") as stream:
        stream.write(sidecar(raw,args.archive.name))
    print(sha(raw),len(raw),len(data))

if __name__=="__main__":
    main()
