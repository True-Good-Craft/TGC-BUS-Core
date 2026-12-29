# Copyright (C) 2025-2026 True Good Craft
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Fail-closed structural verification for BUS Core release artifacts."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import tempfile
import zipfile
from collections import Counter
from pathlib import Path
from typing import Any, Callable


MIN_ONEFILE_BYTES = 1_000_000
REQUIRED_ARCHIVE_ENTRIES = {
    "launcher",
    "PYZ.pyz",
    "python311.dll",
    "core/ui/shell.html",
    "license/SOT.md",
}
# Installed versions refuse to extract an update ZIP with more entries than this
# (core/services/update_extract.py).
MAX_ZIP_ENTRIES = 256
NOTICE_PREFIX = "license/third-party/"
NOTICE_MANIFEST = "MANIFEST.json"


class VerificationError(RuntimeError):
    """The candidate is not a complete BUS Core release artifact."""


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest().upper()


def _archive_reader(path: Path) -> Any:
    try:
        from PyInstaller.archive.readers import CArchiveReader
    except ImportError as exc:  # pragma: no cover - exercised by the release environment
        raise VerificationError("PyInstaller is required to inspect the embedded onefile archive") from exc

    try:
        return CArchiveReader(str(path))
    except Exception as exc:
        raise VerificationError(f"missing or unreadable PyInstaller CArchive: {exc}") from exc


def inspect_executable(
    path: Path,
    *,
    reader_factory: Callable[[Path], Any] | None = None,
) -> dict[str, Any]:
    path = path.resolve(strict=True)
    size = path.stat().st_size
    if size < MIN_ONEFILE_BYTES:
        raise VerificationError(
            f"launcher-only executable ({size} bytes); expected an embedded onefile runtime"
        )

    reader = (reader_factory or _archive_reader)(path)
    entries = {str(name).replace("\\", "/") for name in reader.toc}
    missing = sorted(REQUIRED_ARCHIVE_ENTRIES - entries)
    if missing:
        raise VerificationError(f"embedded archive is missing required entries: {', '.join(missing)}")

    return {
        "artifact": str(path),
        "bytes": size,
        "sha256": _sha256(path),
        "embedded_entries": len(entries),
        "required_entries": sorted(REQUIRED_ARCHIVE_ENTRIES),
    }


def _check_notices(
    archive: zipfile.ZipFile, notices_dir: Path, require_complete: bool
) -> dict[str, Any]:
    """The ZIP must hold the collected notice folder, unchanged and nothing more."""
    try:
        manifest = json.loads((notices_dir / NOTICE_MANIFEST).read_text(encoding="utf-8"))
        components = manifest["components"]
        complete = manifest["complete"] is True and not manifest["problems"]
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise VerificationError(f"collected notice manifest is unreadable: {exc}") from exc
    if require_complete and not complete:
        named = sorted({str(item.get("component")) for item in manifest.get("problems", [])})
        raise VerificationError(f"third-party notices are incomplete: {', '.join(named) or 'not marked complete'}")

    expected = {
        NOTICE_PREFIX + path.relative_to(notices_dir).as_posix(): _sha256(path)
        for path in notices_dir.rglob("*")
        if path.is_file()
    }
    listed = {NOTICE_PREFIX + item["path"]: item["sha256"].upper() for c in components for item in c["files"]}
    stale = sorted(name for name, digest in listed.items() if expected.get(name) != digest)
    if stale:
        raise VerificationError(f"collected notices differ from their manifest: {', '.join(stale)}")

    found: dict[str, zipfile.ZipInfo] = {}
    for info in archive.infolist():
        name = info.filename.replace("\\", "/")
        if not name.casefold().startswith(NOTICE_PREFIX) or name.endswith("/"):
            continue
        if name.casefold() in {other.casefold() for other in found}:
            raise VerificationError(f"ZIP has more than one entry for: {name}")
        found[name] = info
    missing = sorted(set(expected) - set(found))
    if missing:
        raise VerificationError(f"ZIP is missing third-party notices: {', '.join(missing)}")
    extra = sorted(set(found) - set(expected))
    if extra:
        raise VerificationError(f"ZIP has unlisted third-party notices: {', '.join(extra)}")
    altered = sorted(
        name for name, info in found.items()
        if hashlib.sha256(archive.read(info)).hexdigest().upper() != expected[name]
    )
    if altered:
        raise VerificationError(f"ZIP has altered third-party notices: {', '.join(altered)}")
    return {"files": len(expected), "complete": complete}


def inspect_zip(
    path: Path,
    *,
    expected_exe_name: str,
    expected_exe_source: Path | None = None,
    notices_dir: Path | None = None,
    require_complete_notices: bool = False,
    reader_factory: Callable[[Path], Any] | None = None,
) -> dict[str, Any]:
    if require_complete_notices and notices_dir is None:
        raise VerificationError("complete notices were required but no collected notice folder was given")
    path = path.resolve(strict=True)
    notices: dict[str, Any] | str = "not checked"
    with zipfile.ZipFile(path) as archive:
        if len(archive.infolist()) > MAX_ZIP_ENTRIES:
            raise VerificationError(
                f"ZIP has {len(archive.infolist())} entries; installed versions accept at most {MAX_ZIP_ENTRIES}"
            )
        entries = [item.filename.replace("\\", "/") for item in archive.infolist()]
        names = {name for name in entries if not name.endswith("/")}
        required = (expected_exe_name, "README.md", "license/SOT.md")

        # Count before collapsing into sets, so duplicates stay visible.
        counts = Counter(name.rstrip("/").casefold() for name in entries)
        repeated = [name for name in required if counts[name.casefold()] > 1]
        if repeated:
            raise VerificationError(f"ZIP has more than one entry for: {', '.join(repeated)}")

        missing = sorted(set(required) - names)
        if missing:
            raise VerificationError(f"ZIP is missing required entries: {', '.join(missing)}")

        # Directory entries count too: an empty folder is still an extra root.
        unexpected_roots = sorted(
            {name.split("/", 1)[0] for name in entries}
            - {expected_exe_name, "README.md", "license"}
        )
        if unexpected_roots:
            raise VerificationError(f"ZIP has unexpected root entries: {', '.join(unexpected_roots)}")

        exe_info = archive.getinfo(expected_exe_name)
        if exe_info.file_size < MIN_ONEFILE_BYTES:
            raise VerificationError(
                f"ZIP contains a launcher-only executable ({exe_info.file_size} bytes)"
            )

        with tempfile.TemporaryDirectory(prefix="buscore-release-verify-") as temp_dir:
            extracted = Path(temp_dir) / expected_exe_name
            with archive.open(exe_info) as source, extracted.open("wb") as target:
                shutil.copyfileobj(source, target)
            exe_result = inspect_executable(extracted, reader_factory=reader_factory)

        if expected_exe_source is not None:
            source = expected_exe_source.resolve(strict=True)
            source_hash = _sha256(source)
            if exe_result["sha256"] != source_hash:
                raise VerificationError("ZIP executable hash does not match the release executable")

        if notices_dir is not None:
            notices = _check_notices(archive, notices_dir.resolve(strict=True), require_complete_notices)

    return {
        "artifact": str(path),
        "bytes": path.stat().st_size,
        "sha256": _sha256(path),
        "files": sorted(names),
        "embedded_executable_bytes": exe_info.file_size,
        "embedded_executable_sha256": exe_result["sha256"],
        "third_party_notices": notices,
    }


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)

    exe_parser = subparsers.add_parser("exe", help="verify a PyInstaller onefile executable")
    exe_parser.add_argument("path", type=Path)

    zip_parser = subparsers.add_parser("zip", help="verify a complete release ZIP")
    zip_parser.add_argument("path", type=Path)
    zip_parser.add_argument("--expected-exe", required=True)
    zip_parser.add_argument("--expected-exe-source", type=Path)
    zip_parser.add_argument("--notices-dir", type=Path, help="collected notice folder the ZIP must hold")
    zip_parser.add_argument("--require-complete-notices", action="store_true")
    return parser


def main() -> int:
    args = _parser().parse_args()
    try:
        if args.command == "exe":
            result = inspect_executable(args.path)
        else:
            result = inspect_zip(
                args.path,
                expected_exe_name=args.expected_exe,
                expected_exe_source=args.expected_exe_source,
                notices_dir=args.notices_dir,
                require_complete_notices=args.require_complete_notices,
            )
    except (OSError, VerificationError, zipfile.BadZipFile) as exc:
        print(f"[FAIL] {exc}")
        return 1

    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
