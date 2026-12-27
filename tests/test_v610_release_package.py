"""Small synthetic inputs only. No production package or operator invocation."""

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


if __name__ == "__main__":
    unittest.main()
