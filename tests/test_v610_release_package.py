"""Small synthetic inputs only. No production package or operator invocation."""

from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import sys
import io
import json
from pathlib import Path
import stat
import tempfile
import unittest
from unittest.mock import patch
import warnings
import zipfile

from scripts import build_v610_release_package as build
from scripts import check_v610_release_package as check


def blob_id(value):
    return hashlib.sha1(b"blob %d\0" % len(value) + value).hexdigest()


def encoded(obj):
    return (json.dumps(obj) + "\n").encode()


class Fixture:
    """Separate tiny Git model. Unknown calls are test failures, never real commands."""

    def __init__(self, folder, candidate):
        self.root = folder / "root"
        self.root.mkdir()
        self.output = folder / (build.CANDIDATE if candidate else build.FORMAL)
        self.side = folder / (self.output.name + ".sha256")
        self.dest = folder / "extract"
        self.members = folder / "members"
        self.surface = folder / "surface"
        self.plan = folder / "plan"
        self.record = folder / "record"
        self.data = {"a.txt": b"new", "b.txt": b"added", "c.txt": b"review"}
        self.hashes = {p: build.digest(b) for p, b in self.data.items()}
        self.tree = {p: blob_id(b) for p, b in self.data.items()} | {"x.txt": "d" * 40}
        self.old = self.tree | {"a.txt": blob_id(b"old"), "b.txt": blob_id(b"prior")}
        self.reviews = {"c.txt": self.tree["c.txt"]}
        self.base, self.commit, self.tree_id = "a" * 40, "b" * 40, "c" * 40
        self.decisions = {"a.txt": "INCLUDE", "b.txt": "INCLUDE",
                          "c.txt": "CONDITIONAL_INCLUDE", "x.txt": "EXCLUDE"}
        policy = build.digest("".join(f"{p}\t{d}\n" for p, d in self.decisions.items()).encode())
        self.settings = dict(ROOT=self.root, EXCLUDED={"x.txt"}, CONDITIONAL={"c.txt"},
                             REQUIRED={"a.txt"}, REQUIRED_FORMAL={"a.txt", "b.txt"},
                             FORMAL_POLICY=policy, REVIEWS=self.reviews, FORMAL_BASE=self.base,
                             FORMAL_COUNTS=(4, 3, 1, 1), FORMAL_CHANGES={"a.txt", "b.txt"})
        self.options = dict(mode="formal", commit=self.commit, approval="APPROVED_V610_FORMAL",
                            membership=self.members, surface=self.surface, manifest=self.plan,
                            formal_approval=self.record)
        self.responses = {
            ("rev-parse", "--show-toplevel"): (self.root.as_posix() + "\n").encode(),
            ("branch", "--show-current"): b"main\n",
            ("remote", "get-url", "--all", "origin"): b"https://github.com/murayan1982/ai-character-framework.git\n",
            ("rev-parse", "HEAD"): (self.commit + "\n").encode(),
            ("rev-parse", "refs/remotes/origin/main"): (self.commit + "\n").encode(),
            ("rev-parse", self.commit + "^{tree}"): (self.tree_id + "\n").encode(),
            ("rev-list", "--parents", "-n", "1", self.commit): f"{self.commit} {self.base}\n".encode(),
            ("status", "--porcelain=v1", "-z", "--untracked-files=all"): b"",
            ("diff", "--cached", "--name-only"): b"",
        }
        for p, b in self.data.items():
            self.responses["cat-file", "-s", self.tree[p]] = f"{len(b)}\n".encode()
            self.responses["cat-file", "blob", self.tree[p]] = b
        self.calls = []
        self.tables()
        binding = dict(repository="murayan1982/ai-character-framework", branch="main", tag="v6.1.0",
                       source_version="6.1.0", base_commit=self.base, commit=self.commit, tree=self.tree_id)
        self.manifest = dict(binding, schema="FW610_FORMAL_PLAN_V1", mode="formal", archive=build.FORMAL,
                             python="3.12.0", python_bits=64, zlib="1.2.13", path_count=4,
                             included_count=3, conditional_count=1, excluded_count=1,
                             hashes=self.hashes, conditional_reviews=self.reviews)
        self.approval = dict(binding, schema="FW610_FORMAL_APPROVAL_V1", decision="APPROVED",
                             remote_main=self.commit, policy_sha256=policy, approved_by="fixture",
                             approval_id="synthetic-1", issued_at_utc="2026-01-01T00:00:00Z",
                             expires_at_utc="2026-01-02T00:00:00Z")
        self.bind()
        if candidate:
            self.candidate()

    def tables(self):
        for ref, tree in [(self.base, self.old), (self.commit, self.tree)]:
            self.responses["ls-tree", "-rz", ref] = "".join(
                f"100644 blob {o}\t{p}\0" for p, o in sorted(tree.items())).encode()
        self.responses["ls-files", "--stage", "-z"] = "".join(
            f"100644 {o} 0\t{p}\0" for p, o in sorted(self.tree.items())).encode()
        lines = ["path\tmode\toid\tdecision\tsize\tsha256\n"]
        for p, o in sorted(self.tree.items()):
            size = len(self.data[p]) if p in self.data else "-"
            lines.append(f"{p}\t100644\t{o}\t{self.decisions[p]}\t{size}\t{self.hashes.get(p, '-')}\n")
        self.members.write_bytes("".join(lines).encode())
        self.surface.write_bytes(("path\tstatus\told_mode\told_oid\tnew_mode\tnew_oid\n" + "".join(
            f"{p}\tM\t100644\t{self.old[p]}\t100644\t{self.tree[p]}\n" for p in sorted(k for k in self.tree if k not in ("c.txt", "x.txt")))).encode())

    def bind(self, transform=lambda raw: raw, **overrides):
        self.manifest.update(membership_sha256=build.digest(self.members.read_bytes()),
                             surface_sha256=build.digest(self.surface.read_bytes()))
        raw = transform(encoded(self.manifest))
        self.plan.write_bytes(raw)
        self.options["manifest_sha"] = build.digest(raw)
        self.approval.update(manifest_sha256=build.digest(raw))
        self.record.write_bytes(encoded(self.approval | overrides))
        self.options["formal_approval_sha"] = build.digest(self.record.read_bytes())

    def candidate(self):
        del self.old["b.txt"]
        for p in ("a.txt", "b.txt"):
            (self.root / p).write_bytes(self.data[p])
        policy = ("header\n" + "".join(
            f"{p}\t{self.old.get(p, '-')}\t{d}\t-\n" for p, d in self.decisions.items())).encode()
        surface = b"header\nM\ta.txt\t-\t-\nA\tb.txt\t-\t-\n"
        self.members.write_bytes(policy)
        self.surface.write_bytes(surface)
        self.settings.update(BASE=self.commit, POLICY_SHA=build.digest(policy),
                             SURFACE_SHA=build.digest(surface), CANDIDATE_COUNTS=(4, 3, 2, 1))
        self.responses["ls-tree", "-rz", self.commit] = "".join(
            f"100644 blob {o}\t{p}\0" for p, o in self.old.items()).encode()
        self.responses["rev-parse", "origin/main"] = (self.commit + "\n").encode()
        self.responses["status", "--porcelain=v1", "-z", "--untracked-files=all"] = b" M a.txt\0?? b.txt\0"
        raw = encoded(dict(mode="candidate", commit=self.commit, hashes=self.hashes, conditional_approved=True))
        self.plan.write_bytes(raw)
        self.options.update(mode="candidate", approval="APPROVED_V610_CANDIDATE", manifest_sha=build.digest(raw))
        del self.options["formal_approval"], self.options["formal_approval_sha"]

    def git(self, root, *args):
        assert root == self.root and args in self.responses, args
        self.calls.append(args)
        return self.responses[args]

    def cli(self, checker=False, extra=()):
        args = ["fixture"]
        for key, value in self.options.items():
            args.extend(["--" + key.replace("_", "-"), str(value)])
        args.extend(["--archive", str(self.output), "--extract", str(self.dest)]
                    if checker else ["--output", str(self.output)])
        with patch.object(sys, "argv", args + list(extra)), patch("builtins.print") as output:
            try:
                (check if checker else build).main()
            except BaseException:
                output.assert_not_called()
                raise
            output.assert_called_once()


@contextmanager
def fixture(candidate=False):
    with tempfile.TemporaryDirectory() as tmp:
        f = Fixture(Path(tmp).resolve(), candidate)
        with patch.multiple(build, **f.settings), patch.object(build, "git", side_effect=f.git), \
                patch.object(build, "now", return_value=datetime(2026, 1, 1, tzinfo=timezone.utc)):
            yield f


@contextmanager
def rejected(test, f, error=ValueError):
    with test.assertRaises(error):
        yield
    test.assertFalse(f.output.exists() or f.side.exists() or f.dest.exists())


class PackageTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.directory = Path(temp.name).resolve()
        self.root = self.directory / "source"
        self.root.mkdir()
        self.data = {"a.txt": b"alpha", "dir/b.md": b"beta"}
        self.hashes = {key: build.digest(value) for key, value in self.data.items()}
        self.name = "fixture.zip"
        self.raw = build.archive_bytes(self.data, self.hashes)

    def verify(self, raw, sidecar=None):
        check.verify(raw, build.sidecar(raw, self.name) if sidecar is None else sidecar,
                     self.name, self.data, self.hashes)

    def test_deterministic_bytes_and_entries(self):
        self.assertEqual(self.raw, build.archive_bytes(dict(reversed(list(self.data.items()))), self.hashes))
        self.verify(self.raw)
        with zipfile.ZipFile(io.BytesIO(self.raw)) as archive:
            self.assertEqual(archive.namelist(), sorted(self.data))
            for item in archive.infolist():
                self.assertEqual(item.date_time, build.STAMP)
                self.assertEqual(item.external_attr, 0o100644 << 16)
                self.assertEqual(item.compress_type, zipfile.ZIP_DEFLATED)
                self.assertEqual(build.digest(archive.read(item)), self.hashes[item.filename])

    def test_manifest_mismatch_missing_extra_and_required(self):
        for data in ({}, {"a.txt": b"alpha"}, dict(self.data, extra=b"x"),
                     dict(self.data, **{"a.txt": b"other"})):
            with self.subTest(size=len(data)), self.assertRaises(ValueError):
                build.archive_bytes(data, self.hashes)
        with self.assertRaises(ValueError):
            build.archive_bytes(self.data, self.hashes, required={"missing.md"})

    def test_approval_and_mode_required(self):
        for mode, approval in (("candidate", ""), ("formal", "APPROVED_V610_CANDIDATE"),
                               ("other", "APPROVED_V610_FORMAL")):
            with self.subTest(mode=mode), self.assertRaises(ValueError):
                build.load_plan(self.root, mode, "", None, "", None, None, approval)

    def test_external_manifest_binding(self):
        plan = dict(mode="candidate", commit="fixture", hashes=self.hashes, conditional_approved=True)
        raw = json.dumps(plan).encode()
        args = ("candidate", "fixture", self.data.keys())
        self.assertEqual(build.approved_hashes(raw, build.digest(raw), *args), self.hashes)
        with self.assertRaises(ValueError):
            build.approved_hashes(raw, "0" * 64, *args)
        for delta in ({"conditional_approved": 1}, {"mode": "formal"}, {"commit": "other"},
                      {"hashes": {}}, {"hashes": dict(self.hashes, extra="0" * 64)}, {"extra": True}):
            altered = json.dumps(dict(plan, **delta)).encode()
            with self.subTest(delta=delta), self.assertRaises(ValueError):
                build.approved_hashes(altered, build.digest(altered), *args)
        duplicate = raw[:-1] + b', "mode": "candidate"}'
        with self.assertRaises(ValueError):
            build.approved_hashes(duplicate, build.digest(duplicate), *args)

    def test_path_normal_form(self):
        for path in ("", ".", "../a.py", "a/./b.py", "a//b.py", "/a.py", "C:/a.py",
                     r"\\host\share\a.py", "a\\b.py", "a.py:stream", "a\x00.py", "a\n.py",
                     "dir./a.py", "dir /a.py", "COM1.txt", "lpt2.md", "NUL.py", "e\u0301.txt"):
            with self.subTest(path=path), self.assertRaises(ValueError):
                build.validate_names([path])

    def test_collisions(self):
        for names in (["a.py", "a.py"], ["a.py", "A.py"], ["a.py", "a.py/b.txt"],
                      ["a.py/b.txt", "a.py"], ["X/a.py", "x/b.py"], ["ß.py", "SS.py"]):
            with self.subTest(names=names), self.assertRaises(ValueError):
                build.validate_names(names)

    def test_private_and_excluded_paths(self):
        for path in ("a/.env", ".env.example", "a/.env.example", "a/.git/file.py",
                     "a/.venv-v610/a.py", "a/build/a.py", "vendor/a.py", "logs/a.txt",
                     "a/credentials/key.txt", "private/a.md", "approval.json", "source_token.json",
                     "cache/data.txt", "a/release/file.py", "a.mp3", "x.zip", "test.log"):
            with self.subTest(path=path), self.assertRaises(ValueError):
                build.validate_names([path])
        build.validate_names([".env.example"], template=True)

    def test_nonregular_and_reparse_metadata(self):
        for mode, attrs in ((stat.S_IFLNK, 0), (stat.S_IFIFO, 0),
                            (stat.S_IFREG, stat.FILE_ATTRIBUTE_REPARSE_POINT)):
            with patch.object(Path, "lstat") as inspect:
                inspect.return_value.st_mode = mode
                inspect.return_value.st_file_attributes = attrs
                with self.assertRaises(ValueError):
                    build.audit_file(self.root / "file")

    def test_bad_sidecars(self):
        for value in (b"", build.sidecar(self.raw, "other.zip"), build.sidecar(b"x", self.name),
                      build.sidecar(self.raw, self.name).rstrip(), build.sidecar(self.raw, self.name).upper()):
            with self.subTest(length=len(value)), self.assertRaises(ValueError):
                self.verify(self.raw, value)

    def test_archive_corruption(self):
        for offset in (self.raw.index(b"PK\x01\x02") + 16, self.raw.index(b"PK\x03\x04") + 36):
            bad = bytearray(self.raw)
            bad[offset] ^= 1
            with self.assertRaises((ValueError, zipfile.BadZipFile, RuntimeError)):
                self.verify(bytes(bad))

    def test_encryption_and_special_metadata(self):
        for offset, value in ((8, 1), (40, 0), (41, 0xA0)):
            bad = bytearray(self.raw)
            bad[bad.index(b"PK\x01\x02") + offset] = value
            with self.subTest(offset=offset), self.assertRaises(ValueError):
                self.verify(bytes(bad))

    def test_size_ratio_total_and_count(self):
        for key, limit in (("MAX_MEMBER", 4), ("MAX_TOTAL", 8), ("MAX_COUNT", 1),
                           ("MAX_ARCHIVE", 1), ("MAX_RATIO", 0)):
            with self.subTest(key=key), patch.object(build, key, limit), self.assertRaises(ValueError):
                self.verify(self.raw)

    def test_archive_wrong_entries(self):
        for names in (["a.txt", "a.txt"], ["../a.txt"], ["dir/b.md", "a.txt"], ["extra.txt"]):
            stream = io.BytesIO()
            with warnings.catch_warnings(), zipfile.ZipFile(stream, "w") as archive:
                warnings.simplefilter("ignore")
                for name in names:
                    archive.writestr(name, b"x")
            with self.assertRaises(ValueError):
                self.verify(stream.getvalue())

    def test_output_and_extraction_protection(self):
        output = self.directory / self.name
        build.write_pair(output, self.raw, self.root)
        self.assertEqual(output.read_bytes(), self.raw)
        with self.assertRaises(ValueError):
            build.write_pair(output, self.raw, self.root)
        with self.assertRaises(ValueError):
            build.write_pair(self.root / self.name, self.raw, self.root)
        destination = self.directory / "verified"
        args = (self.raw, build.sidecar(self.raw, self.name), self.name, self.data, self.hashes)
        with self.assertRaises(ValueError):
            check.extract_verified(*args, self.root / "inside", self.root)
        with self.assertRaises(ValueError):
            check.extract_verified(self.raw, b"bad", *args[2:], destination, self.root)
        self.assertFalse(destination.exists())
        check.extract_verified(*args, destination, self.root)
        self.assertEqual((destination / "dir/b.md").read_bytes(), b"beta")
        with self.assertRaises(FileExistsError):
            check.extract_verified(*args, destination, self.root)

    def test_partial_write_is_removed(self):
        output = self.directory / self.name
        with patch.object(build.os, "fsync", side_effect=OSError), self.assertRaises(OSError):
            build.write_pair(output, self.raw, self.root)
        self.assertFalse(output.exists())
        self.assertFalse(output.with_suffix(".zip.sha256").exists())

    def test_fp01_candidate_compatibility(self):
        for key, value in {
            "BASE": "213fdd82a4a31501321685cb0181588d0e3fa732",
            "POLICY_SHA": "a894efda059b31c6f4a642537f2dfbda862c24f045c267bbf394ee3a2d42fbab",
            "SURFACE_SHA": "f7639dfd4fcaed796e515d38fe8c06adfd7487a8e3db060787f913976b22c14a",
            "CANDIDATE_COUNTS": (680, 677, 21, 15),
            "CANDIDATE": "ai-character-framework_v6.1.0-candidate.zip",
        }.items():
            with self.subTest(key=key):
                self.assertEqual(getattr(build, key), value)
        self.assertEqual(len(build.REQUIRED), 22)
        with fixture(candidate=True) as f:
            self.assertEqual(build.load_plan(f.root, **f.options)[2], {"a.txt", "b.txt"})
            self.assertEqual(build.collect(f.root, f.options), (f.data, f.hashes))
            f.cli()
            f.cli(True)
            self.assertEqual(f.output.read_bytes(), build.archive_bytes(f.data, f.hashes))

    def test_fp02_candidate_contract_rejections(self):
        for key, value in (("BASE", ""), ("POLICY_SHA", ""), ("SURFACE_SHA", ""),
                           ("CANDIDATE_COUNTS", (4, 3, 3, 1)), ("REQUIRED", {"missing.md"})):
            with self.subTest(key=key), fixture(True) as f, patch.object(build, key, value), rejected(self, f):
                f.cli()
        for case in ("name", "approval", "extra", "table", "legacy"):
            with self.subTest(case=case), fixture(True) as f:
                if case == "name":
                    f.output = f.output.with_name(build.FORMAL)
                if case == "approval":
                    f.options.update(approval="APPROVED_V610_FORMAL")
                if case == "table":
                    f.members.write_bytes(b"bad")
                if case == "legacy":
                    f.output = f.output.with_name(build.FORMAL)
                    f.options.update(mode="formal", approval="APPROVED_V610_FORMAL", formal_approval=f.record,
                                     formal_approval_sha=build.digest(f.record.read_bytes()))
                with rejected(self, f, SystemExit if case == "extra" else ValueError):
                    f.cli(extra=["--formal-approval", str(f.record)] if case == "extra" else [])

    def test_fp03_formal_fixture_success(self):
        pairs = []
        for side in "AB":
            with self.subTest(side=side), fixture() as f:
                self.assertEqual(build.load_plan(f.root, **f.options), (f.tree, f.hashes, set()))
                self.assertEqual(build.collect(f.root, f.options), (f.data, f.hashes))
                f.cli()
                f.cli(True)
                pairs.append((f.output.read_bytes(), f.side.read_bytes()))
                self.assertEqual({p: (f.dest / p).read_bytes() for p in f.data}, f.data)
                self.assertEqual({a[2] for a in f.calls if a[:2] == ("cat-file", "blob")},
                                 {f.tree[p] for p in f.data})
        self.assertEqual(*pairs)

    def test_fp04_repository_identity(self):
        for key in (("rev-parse", "--show-toplevel"), ("branch", "--show-current"),
                    ("remote", "get-url", "--all", "origin"), None):
            for bad in ("", "other"):
                with self.subTest(key=key, bad=bad), fixture() as f:
                    if key:
                        f.responses[key] = bad.encode()
                    else:
                        f.bind(remote_main=bad)
                    with rejected(self, f):
                        f.cli()
                    self.assertEqual(bool(f.calls), bool(key))
                    if key:
                        self.assertEqual(f.calls[-1], key)

    def test_fp05_commit_tree_binding(self):
        for case in ("head", "tracking", "commit", "tree", "merge", "parent", "unborn", "missing-change"):
            with self.subTest(case=case), fixture() as f:
                key = ("rev-list", "--parents", "-n", "1", f.commit)
                if case == "commit":
                    f.options.update(commit="0" * 40)
                elif case == "missing-change":
                    f.old["a.txt"] = f.tree["a.txt"]
                    f.tables()
                    f.bind()
                elif case in ("merge", "parent", "unborn"):
                    f.responses[key] = {"merge": f"{f.commit} {f.base} {f.base}\n",
                                        "parent": f"{f.commit} {f.tree_id}\n", "unborn": ""}[case].encode()
                else:
                    ref = {"head": "HEAD", "tracking": "refs/remotes/origin/main", "tree": f.commit + "^{tree}"}
                    f.responses["rev-parse", ref[case]] = b"0" * 40 + b"\n"
                with rejected(self, f):
                    f.cli()
                self.assertFalse(any(k[0] == "cat-file" for k in f.calls))

    def test_fp06_clean_index_no_overlays(self):
        for kind, value in (("status", b"?? x\0"), ("status", b" M a.txt\0"),
                            ("diff", b"a.txt\n"), ("ls-files", b"")):
            with self.subTest(kind=kind, value=value), fixture() as f:
                key = next(k for k in f.responses if k[0] == kind)
                f.responses[key] = value
                with rejected(self, f):
                    f.cli()
                self.assertEqual(f.calls[-1], key)

    def test_fp07_approval_binding_and_expiry(self):
        for delta in (dict(issued_at_utc="2026-01-01T00:00:01Z"), dict(expires_at_utc="2026-01-01T00:00:00Z"),
                      dict(expires_at_utc="2025-12-31T00:00:00Z"), dict(issued_at_utc="2026-02-30T00:00:00Z"),
                      dict(approved_by=" "), dict(approval_id="a\nb"), dict(decision="SELF"),
                      dict(manifest_sha256="0" * 64), dict(policy_sha256="0" * 64), dict(extra=True)):
            with self.subTest(delta=delta), fixture() as f:
                f.bind(**delta)
                with rejected(self, f):
                    f.cli()
                self.assertFalse(f.calls)
        for case in ("formal_approval", "formal_approval_sha", "wrong", "tamper", "flag"):
            with self.subTest(case=case), fixture() as f:
                if case in f.options:
                    del f.options[case]
                elif case == "wrong":
                    f.options.update(formal_approval_sha="0" * 64)
                elif case == "tamper":
                    f.plan.write_bytes(b"{}\n")
                with rejected(self, f, ValueError if case in ("wrong", "tamper") else SystemExit):
                    f.cli(extra=["--self-approved"] if case == "flag" else [])
                self.assertFalse(f.calls)

    def test_fp08_strict_schema_and_cli(self):
        for case, transform in {
            "unknown": lambda b: b'{"extra":0,' + b[1:],
            "duplicate": lambda b: b'{"mode":"formal",' + b[1:],
            "bool": lambda b: b.replace(b'"conditional_count": 1', b'"conditional_count": true'),
            "float": lambda b: b.replace(b"64,", b"64.0,"),
            "nan": lambda b: b'{"bad":NaN,' + b[1:],
            "utf8": lambda b: b"\xff" + b, "bom": lambda b: b"\xef\xbb\xbf" + b,
            "crlf": lambda b: b.replace(b"\n", b"\r\n"), "lf": lambda b: b.rstrip(),
        }.items():
            with self.subTest(case=case), fixture() as f:
                f.bind(transform)
                with rejected(self, f):
                    f.cli()
                self.assertFalse(f.calls)
        for flag in ("--mode=formal", "--mode=unknown", "--manifest=bad", "--form=bad"):
            with self.subTest(flag=flag), fixture() as f, rejected(self, f, SystemExit):
                f.cli(extra=[flag])

    def test_fp09_membership_surface_binding(self):
        for case in ("members", "surface", "header", "order", "size", "count", "unexpected", "swap", "classification"):
            with self.subTest(case=case), fixture() as f:
                if case in ("members", "surface"):
                    getattr(f, case).write_bytes(b"x")
                else:
                    if case == "count":
                        f.manifest.update(path_count=5)
                    elif case == "unexpected":
                        f.old["x.txt"] = "e" * 40
                        f.tables()
                    elif case == "swap":
                        for table in (f.data, f.hashes, f.decisions, f.old, f.tree):
                            table["z.txt"] = table.pop("a.txt")
                        with patch.object(build, "REQUIRED_FORMAL", {"b.txt"}), \
                                patch.object(build, "FORMAL_CHANGES", {"z.txt", "b.txt"}):
                            f.tables()
                            f.bind()
                            with rejected(self, f):
                                f.cli()
                        continue
                    elif case == "classification":
                        f.decisions["a.txt"] = "CONDITIONAL_INCLUDE"
                        f.tables()
                    elif case == "header":
                        f.surface.write_bytes(f.surface.read_bytes().replace(b"status", b"state"))
                    elif case == "order":
                        lines = f.surface.read_bytes().splitlines(keepends=True)
                        f.surface.write_bytes(lines[0] + lines[2] + lines[1])
                    else:
                        f.members.write_bytes(f.members.read_bytes().replace(b"\t3\t", b"\t03\t"))
                    f.bind()
                with rejected(self, f):
                    f.cli()

    def test_fp10_exact_required_membership(self):
        self.assertEqual(build.REQUIRED_FORMAL, build.REQUIRED | {"docs/v610_application_migration.md"})
        for case in ("required", "subset", "superset", "duplicate", "wrong"):
            with self.subTest(case=case), fixture() as f:
                if case == "required":
                    with patch.object(build, "REQUIRED_FORMAL", {"docs/v610_application_migration.md"}), rejected(self, f):
                        f.cli()
                    continue
                if case == "duplicate":
                    f.members.write_bytes(f.members.read_bytes() + f.members.read_bytes().splitlines(True)[1])
                elif case == "subset":
                    del f.hashes["b.txt"]
                else:
                    f.hashes["b.txt" if case == "wrong" else "other.txt"] = "0" * 64
                f.bind()
                with rejected(self, f):
                    f.cli()

    def test_fp11_conditional_and_exclusions(self):
        self.assertEqual(set(build.REVIEWS), build.CONDITIONAL)
        for case in ("exclude", "conditional", "review", "oid", "exception", "control"):
            with self.subTest(case=case), fixture() as f:
                if case == "exclude":
                    f.decisions["x.txt"] = "INCLUDE"
                if case == "conditional":
                    f.decisions["c.txt"] = "INCLUDE"
                if case == "review":
                    f.manifest["conditional_reviews"] = {}
                if case == "oid":
                    f.tree["c.txt"] = f.old["c.txt"] = "f" * 40
                f.tables()
                f.bind()
                if case == "control":
                    f.cli()
                else:
                    with rejected(self, f):
                        if case == "exception":
                            build.validate_names(["other/operator_token.py"], template=True)
                        else:
                            f.cli()
                self.assertFalse(any(k[0] == "cat-file" and k[-1] == f.tree["x.txt"] for k in f.calls))

    def test_fp12_unsafe_paths_and_collisions(self):
        for names in (["/x.txt"], ["../x.txt"], ["aux.py"], ["a.py", "A.py"], ["a.py", "a.py/b.py"],
                      ["e\u0301.py", "\u00e9.py"], ["a/secret.py"], ["private/a.py"], ["x.zip"]):
            with self.subTest(names=names), self.assertRaises(ValueError):
                build.validate_names(names, template=True, exclusions=True)

    def test_fp13_external_files_and_modes(self):
        for case in ("mode", "kind", "hardlink", "alias", "inside", "relative", "link", "reparse", "existing"):
            with self.subTest(case=case), fixture() as f:
                key = ("ls-tree", "-rz", f.commit)
                if case in ("mode", "kind"):
                    f.responses[key] = f.responses[key].replace(b"100644 blob",
                                                                b"120000 blob" if case == "mode" else b"100644 tree")
                elif case == "hardlink":
                    (f.root / "link").hardlink_to(f.plan)
                elif case == "alias":
                    f.options.update(surface=f.members)
                elif case == "inside":
                    f.output = f.root / build.FORMAL
                elif case == "relative":
                    f.options.update(surface=Path("relative"))
                elif case in ("link", "reparse"):
                    with patch.object(Path, "lstat") as inspect:
                        inspect.return_value.st_mode = stat.S_IFLNK if case == "link" else stat.S_IFREG
                        inspect.return_value.st_file_attributes = 0 if case == "link" else stat.FILE_ATTRIBUTE_REPARSE_POINT
                        with self.assertRaises(ValueError):
                            build.audit_file(f.plan)
                    continue
                elif case == "existing":
                    f.output.write_bytes(b"keep")
                    with self.assertRaises(ValueError):
                        f.cli()
                    self.assertEqual(f.output.read_bytes(), b"keep")
                    continue
                with rejected(self, f):
                    f.cli()

    def test_fp14_blob_integrity_and_read_race(self):
        for case in ("oid", "size", "sha", "oversize", "race"):
            with self.subTest(case=case), fixture() as f:
                oid = f.tree["a.txt"]
                if case == "race":
                    key = build.identity(f.plan)
                    with patch.object(build, "identity", side_effect=[key, (0, 0, 0, 0)]) as spy, rejected(self, f):
                        build.strict_read(f.plan, build.MAX_MEMBER)
                    self.assertEqual(spy.call_count, 2)
                    continue
                if case == "sha":
                    f.hashes["a.txt"] = "0" * 64
                    f.tables()
                    f.bind()
                elif case == "oversize":
                    f.responses["cat-file", "-s", oid] = b"16777217\n"
                else:
                    f.responses["cat-file", "blob", oid] = b"bad" if case == "oid" else b"long"
                with rejected(self, f):
                    f.cli()
                self.assertEqual(("cat-file", "blob", oid) in f.calls, case != "oversize")

    def test_fp15_prepost_binding_and_write_failure(self):
        for case in ("ref", "plan", "tree", "partial", "readback", "existing"):
            with self.subTest(case=case), fixture() as f:
                if case == "existing":
                    f.side.write_bytes(b"keep")
                    with self.assertRaises(ValueError):
                        f.cli()
                    self.assertEqual(f.side.read_bytes(), b"keep")
                    self.assertFalse(f.output.exists())
                    continue
                if case == "partial":
                    with patch.object(build.os, "fsync", side_effect=[None, OSError()]) as spy, rejected(self, f, OSError):
                        f.cli()
                    self.assertEqual(spy.call_count, 2)
                    continue
                original = build.strict_read
                events = []

                def changed(path, limit):
                    value, key = original(path, limit)
                    if path == f.output:
                        events.append("written")
                        if case == "readback":
                            return b"x", key
                        if case == "plan":
                            f.plan.write_bytes(b"{}\n")
                        if case == "tree":
                            f.responses["rev-parse", f.commit + "^{tree}"] = b""
                    return value, key

                if case == "ref":
                    archive = build.archive_bytes

                    def moved(*args, **kwargs):
                        events.append("prepared")
                        f.responses["rev-parse", "HEAD"] = b""
                        return archive(*args, **kwargs)

                    with patch.object(build, "archive_bytes", moved), rejected(self, f):
                        f.cli()
                else:
                    with patch.object(build, "strict_read", changed), rejected(self, f):
                        f.cli()
                self.assertTrue(events)

    def test_fp16_capacity_and_runtime_limits(self):
        # Twelve repeated bytes compress to fewer bytes. Find an exact integral ratio.
        for length in range(12, 100):
            data = {"r.txt": b"a" * length}
            hashes = {"r.txt": build.digest(data["r.txt"])}
            raw = build.archive_bytes(data, hashes)
            with zipfile.ZipFile(io.BytesIO(raw)) as archive:
                compressed = archive.getinfo("r.txt").compress_size
            if length % compressed == 0:
                break
        self.assertEqual(length % compressed, 0)
        with patch.object(build, "MAX_RATIO", length // compressed):
            self.assertEqual(build.archive_bytes(data, hashes), raw)
        with patch.object(build, "MAX_RATIO", length // compressed - 1), self.assertRaises(ValueError):
            build.archive_bytes(data, hashes)
        for key, boundary in (("MAX_MEMBER", 5), ("MAX_TOTAL", 9), ("MAX_COUNT", 2),
                              ("MAX_ARCHIVE", len(self.raw)), ("MAX_RATIO", 1)):
            with self.subTest(key=key):
                with patch.object(build, key, boundary):
                    self.verify(self.raw)
                with patch.object(build, key, boundary - 1), self.assertRaises(ValueError):
                    self.verify(self.raw)
        for obj, key, value in ((build.platform, "python_version", lambda: "3.12.1"),
                                (build.zlib, "ZLIB_RUNTIME_VERSION", "0")):
            with self.subTest(key=key), fixture() as f, patch.object(obj, key, value), rejected(self, f):
                f.cli()

    def test_fp17_formal_names_and_sidecar(self):
        for case in ("name", "mode", "digest", "extra", "lf", "format", "hardlink", "archive-link"):
            with self.subTest(case=case), fixture() as f:
                f.cli()
                good = f.side.read_bytes()
                if case == "name":
                    f.output = f.output.with_name(build.CANDIDATE)
                elif case == "mode":
                    f.options["mode"] = "candidate"
                elif case == "hardlink":
                    (f.root / "other").hardlink_to(f.side)
                elif case == "archive-link":
                    (f.root / "other").hardlink_to(f.output)
                else:
                    f.side.write_bytes({"digest": build.sidecar(b"x", build.FORMAL), "extra": good + b"x\n",
                                        "lf": good.rstrip(), "format": good.replace(b"  ", b" ")}[case])
                with self.assertRaises(SystemExit if case == "mode" else ValueError):
                    f.cli(True)
                self.assertFalse(f.dest.exists())

    def test_fp18_formal_archive_and_extraction_rejections(self):
        for case in ("crc", "attr", "encrypted", "order", "extra", "missing", "existing", "readback", "ref"):
            with self.subTest(case=case), fixture() as f:
                f.cli()
                raw = bytearray(f.output.read_bytes())
                if case in ("existing", "readback", "ref"):
                    if case == "existing":
                        f.dest.mkdir()
                        with self.assertRaises(ValueError):
                            f.cli(True)
                        self.assertFalse(list(f.dest.iterdir()))
                        continue
                    original = build.strict_read
                    seen = []

                    def changed(path, limit):
                        value, key = original(path, limit)
                        if path.parent == f.dest:
                            seen.append(path)
                            if case == "readback":
                                return b"bad", key
                            f.responses["rev-parse", "HEAD"] = b""
                        return value, key

                    with patch.object(build, "strict_read", changed), self.assertRaises(ValueError):
                        f.cli(True)
                    self.assertTrue(seen)
                    continue
                if case in ("order", "extra", "missing"):
                    names = sorted(f.data)
                    names = {"order": names[::-1], "extra": names + ["z.txt"], "missing": names[:-1]}[case]
                    stream = io.BytesIO()
                    with zipfile.ZipFile(stream, "w") as archive:
                        for name in names:
                            archive.writestr(name, b"x")
                    raw = stream.getvalue()
                else:
                    raw[raw.index(b"PK\x01\x02") + {"crc": 16, "attr": 40, "encrypted": 8}[case]] ^= 1
                f.output.write_bytes(raw)
                f.side.write_bytes(build.sidecar(raw, build.FORMAL))
                with patch.object(check, "verify", wraps=check.verify) as spy, \
                        self.assertRaises((ValueError, zipfile.BadZipFile)):
                    f.cli(True)
                spy.assert_called_once()
                self.assertFalse(f.dest.exists())


if __name__ == "__main__":
    unittest.main()
