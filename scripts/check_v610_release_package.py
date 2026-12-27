"""Verify a v6.1.0 archive against independently approved source bytes."""

from __future__ import annotations

import io
from pathlib import Path
import shutil
import stat
import zipfile

if __package__:
    from . import build_v610_release_package as build
else:
    import build_v610_release_package as build


def verify(raw, sidecar, basename, expected, hashes, *, required=(), template=False):
    check = build.require
    check(len(raw) <= build.MAX_ARCHIVE and sidecar == build.sidecar(raw, basename))
    build.validate_bytes(expected, hashes, required=required, template=template)
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        entries = archive.infolist()
        names = [item.filename for item in entries]
        build.validate_names(names, template=template)
        check(names == sorted(expected) and not archive.comment)
        total = 0
        for item in entries:
            check(item.orig_filename == item.filename and not item.is_dir())
            check(item.create_system == 3 and item.external_attr == build.MODE << 16)
            check(stat.S_ISREG(item.external_attr >> 16) and not item.flag_bits & 1)
            check(item.compress_type == zipfile.ZIP_DEFLATED and item.date_time == build.STAMP)
            check(not item.extra and not item.comment)
            check(item.file_size <= build.MAX_MEMBER and item.file_size == len(expected[item.filename]))
            check(item.file_size <= build.MAX_RATIO * max(1, item.compress_size))
            total += item.file_size
            check(total <= build.MAX_TOTAL)
        for item in entries:
            with archive.open(item) as stream:
                value = stream.read(item.file_size + 1)
            check(value == expected[item.filename] and build.digest(value) == hashes[item.filename])
        check(archive.testzip() is None)
    check(raw == build.archive_bytes(expected, hashes, required=required, template=template))


def extract_verified(raw, sidecar, name, expected, hashes, destination, root, *, required=(), template=False):
    verify(raw, sidecar, name, expected, hashes, required=required, template=template)
    build.external(destination, root)
    destination.mkdir()
    try:
        for member, value in sorted(expected.items()):
            target = destination / member
            target.parent.mkdir(parents=True, exist_ok=True)
            build.external(target, root)
            build.require(target.is_relative_to(destination))
            with target.open("xb") as stream:
                stream.write(value)
            build.require(build.read_regular(target) == value)
    except BaseException:
        shutil.rmtree(destination)
        raise


def check_formal(archive, destination, options):
    build.require(archive.name == build.FORMAL)
    baseline = build.formal_plan(build.ROOT, **options)
    data, hashes = build.formal_collect(build.ROOT, options, baseline)
    checksum = archive.with_name(archive.name + ".sha256")
    pair = {archive: build.strict_read(archive, build.MAX_ARCHIVE),
            checksum: build.strict_read(checksum, build.MAX_MEMBER)}
    raw = pair[archive][0]
    verify(raw, pair[checksum][0], archive.name, data, hashes,
           required=build.REQUIRED_FORMAL, template=True)
    if destination is not None:
        build.new_path(destination)
        build.require(build.formal_plan(build.ROOT, **options) == baseline)
        destination.mkdir()
        directories = {destination}
        files = {}
        for member, value in sorted(data.items()):
            target = destination / member
            build.require(target.is_relative_to(destination))
            for parent in reversed(target.relative_to(destination).parents):
                folder = destination / parent
                if folder not in directories:
                    build.new_path(folder)
                    folder.mkdir()
                    directories.add(folder)
                build.audit_file(folder, directory=True)
            files[target] = build.write_new(target, value, {})
        # Leave interrupted extractions for inspection. Never remove a shared tree.
        actual = set()
        for folder in directories:
            build.audit_file(folder, directory=True)
            actual.update(p.as_posix() for p in folder.iterdir())
        build.require(actual == {p.as_posix() for p in (directories - {destination}) | files.keys()})
        for member, value in data.items():
            target = destination / member
            build.require(build.strict_read(target, build.MAX_MEMBER) == (value, files[target]))
    for path, snapshot in pair.items():
        build.require(build.strict_read(path, len(snapshot[0])) == snapshot)
    build.require(build.formal_plan(build.ROOT, **options) == baseline)
    return data, raw


def main():
    parser = build.arguments("Check an approved archive against fixed source bytes.")
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--extract", type=Path)
    options = vars(parser.parse_args())
    archive = options.pop("archive")
    destination = options.pop("extract")
    if options["mode"] == "formal":
        data, raw = check_formal(archive, destination, options)
    else:
        build.external(archive, build.ROOT)
        build.require(archive.name == build.CANDIDATE)
        data, hashes = build.collect(build.ROOT, options)
        raw = build.read_regular(archive, limit=build.MAX_ARCHIVE)
        checksum = build.read_regular(archive.with_name(archive.name + ".sha256"))
        args = (raw, checksum, archive.name, data, hashes)
        if destination is None:
            verify(*args, required=build.REQUIRED, template=True)
        else:
            extract_verified(*args, destination, build.ROOT, required=build.REQUIRED, template=True)
    print("Package verified", len(data), build.digest(raw))


if __name__ == "__main__":
    try:
        main()
    except Exception:
        raise SystemExit("Package rejected") from None
