# Copyright (C) 2025-2026 True Good Craft
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Offline checks on release distribution evidence.

``verify`` compares saved files about one release: the build record, the resolved tag,
the release metadata, the manifest and the downloaded ZIP. It reads only the files named
on the command line. It makes no requests, runs no Git and writes nothing. It does not
verify signatures, and saved files do not show what is hosted now.

Exit codes: 0 consistent, 1 conflicting evidence, 2 incomplete evidence, 3 the manifest
is behind this release, 4 the manifest has moved past it.
"""
from __future__ import annotations

import argparse
import codecs
import hashlib
import json
import re
import sys
import zipfile
from pathlib import Path

CONSISTENT, CONFLICT, INCOMPLETE, STALE, SUPERSEDED = range(5)
PRODUCT = "BUS-Core"
DOWNLOAD_BASE = "https://lighthouse.buscore.ca/releases/"
RELEASE_PAGE = "https://github.com/True-Good-Craft/TGC-BUS-Core/releases/tag/"
# Clients stop reading a manifest here.
MANIFEST_LIMIT = 65_536
VERSION_RE = re.compile(r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)")
COMMIT_RE = re.compile(r"[0-9a-f]{40}")
SHA256_RE = re.compile(r"[0-9a-fA-F]{64}")


class Report:
    """What was compared, kept apart by kind of result."""

    def __init__(self) -> None:
        self.lines: list[str] = []
        self.counts = {CONFLICT: 0, INCOMPLETE: 0, STALE: 0, SUPERSEDED: 0}
        self.sizes: list[tuple[str, int]] = []
        self.digests: list[tuple[str, str]] = []

    def _add(self, tag: str, message: str, kind: int | None = None) -> None:
        self.lines.append(f"[{tag}] {message}")
        if kind is not None:
            self.counts[kind] += 1

    def info(self, message: str) -> None:
        self._add("INFO", message)

    def ok(self, message: str) -> None:
        self._add("OK", message)

    def conflict(self, message: str) -> None:
        self._add("CONFLICT", message, CONFLICT)

    def missing(self, message: str) -> None:
        self._add("MISSING", message, INCOMPLETE)

    def stale(self, message: str) -> None:
        self._add("STALE", message, STALE)

    def superseded(self, message: str) -> None:
        self._add("SUPERSEDED", message, SUPERSEDED)

    @property
    def code(self) -> int:
        for kind in (CONFLICT, INCOMPLETE, STALE, SUPERSEDED):
            if self.counts[kind]:
                return kind
        return CONSISTENT

    def expect(self, label: str, actual: object, expected: object) -> None:
        """An absent value is missing evidence. A different one is a conflict."""
        if actual is None:
            self.missing(f"{label} is absent.")
        elif actual != expected:
            self.conflict(f"{label} is {actual!r}, expected {expected!r}.")

    def field(self, holder: object, key: str, kind: type, label: str):
        """A required value of one type. Its absence is missing evidence."""
        value = holder.get(key) if isinstance(holder, dict) else None
        if not isinstance(value, kind) or (kind is int and isinstance(value, bool)):
            self.missing(f"{label} is absent or not a {kind.__name__}.")
            return None
        return value

    def size(self, source: str, value: int | None) -> None:
        if value is not None:
            self.sizes.append((source, value))

    def digest(self, source: str, value: str | None) -> None:
        if value is None:
            return
        if SHA256_RE.fullmatch(value):
            self.digests.append((source, value.lower()))
        else:
            self.conflict(f"{source} is not a SHA-256.")

    def agree(self, what: str, observations: list[tuple[str, object]]) -> None:
        if len({value for _, value in observations}) > 1:
            listed = "; ".join(f"{source} {value}" for source, value in observations)
            self.conflict(f"The ZIP {what} differs: {listed}.")
        elif len(observations) > 1:
            self.ok(f"ZIP {what} {observations[0][1]} agrees across {len(observations)} sources.")


class _Repeated(ValueError):
    pass


def _no_repeats(pairs: list[tuple[str, object]]) -> dict[str, object]:
    found: dict[str, object] = {}
    for key, value in pairs:
        if key in found:
            raise _Repeated(key)
        found[key] = value
    return found


def _read(report: Report, path: str | None, label: str) -> bytes | None:
    if path is None:
        report.missing(f"No {label} was given.")
        return None
    try:
        return Path(path).read_bytes()
    except OSError as exc:
        report.missing(f"The {label} cannot be read ({type(exc).__name__}).")
        return None


def _decode(data: bytes) -> str:
    # Windows PowerShell saves redirected output as UTF-16.
    if data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return data.decode("utf-16")
    return data.decode("utf-8-sig")


def _object(report: Report, data: bytes | None, label: str) -> dict | None:
    if data is None:
        return None
    try:
        value = json.loads(_decode(data), object_pairs_hook=_no_repeats)
    except _Repeated as exc:
        report.conflict(f"The {label} repeats the key {str(exc)!r}.")
        return None
    except (UnicodeDecodeError, ValueError, RecursionError):
        report.missing(f"The {label} is not readable JSON.")
        return None
    if not isinstance(value, dict):
        report.missing(f"The {label} is not a JSON object.")
        return None
    return value


def _hash(stream) -> tuple[int, str]:
    digest, size = hashlib.sha256(), 0
    for block in iter(lambda: stream.read(1 << 20), b""):
        digest.update(block)
        size += len(block)
    return size, digest.hexdigest()


def _names(entries: list, report: Report, label: str) -> dict[str, dict]:
    """Entries by name. Repeated names, ignoring case, are a conflict."""
    found: dict[str, dict] = {}
    seen: set[str] = set()
    for entry in entries:
        name = report.field(entry, "name", str, f"A name in {label}")
        if name is None:
            continue
        if name.casefold() in seen:
            report.conflict(f"{label} lists {name} more than once.")
        seen.add(name.casefold())
        found[name] = entry
    return found


def check_record(report: Report, record: dict, version: str) -> tuple[str | None, tuple | None]:
    """The record must describe a signed release of this version. Returns commit and EXE."""
    asset, executable = f"{PRODUCT}-{version}.zip", f"{PRODUCT}-{version}.exe"
    report.expect("Build record schema", record.get("schema"), 1)
    report.expect("Build record mode", record.get("mode"), "release")
    report.expect("Build record signed", record.get("signed"), True)
    report.expect("Build record public_version", record.get("public_version"), version)
    report.expect("Build record effective_version", record.get("effective_version"), version)

    source = report.field(record, "source", dict, "Build record source")
    commit = report.field(source, "commit", str, "Build record source commit")
    if source is not None:
        report.expect("Build record source status", source.get("status"), "clean")
        for key in ("changed_paths", "ignored_bundled_paths", "hidden_paths"):
            listed = report.field(source, key, list, f"Build record {key}")
            if listed:
                report.conflict(f"Build record {key} is not empty.")
    if commit is not None and not COMMIT_RE.fullmatch(commit):
        report.conflict("Build record source commit is not a full commit ID.")

    artifacts = _names(
        report.field(record, "artifacts", list, "Build record artifacts") or [], report, "The build record"
    )
    found = None
    for name in (asset, executable):
        if name not in artifacts:
            report.missing(f"The build record has no artifact named {name}.")
            continue
        item = artifacts[name]
        size = report.field(item, "bytes", int, f"Build record size of {name}")
        digest = report.field(item, "sha256", str, f"Build record SHA-256 of {name}")
        if name == asset:
            report.size("build record", size)
            report.digest("build record", digest)
            report.expect(
                "Build record executable inside the ZIP", item.get("executable"),
                {"name": executable, "signature_status": "Valid"},
            )
        else:
            report.expect(f"Build record signature status of {name}", item.get("signature_status"), "Valid")
            if size is not None and digest is not None:
                found = (size, digest.lower())
    return commit, found


def check_tag(report: Report, data: bytes | None, version: str) -> str | None:
    """The commit a tag resolves to, from saved ``git ls-remote`` lines."""
    if data is None:
        return None
    try:
        text = _decode(data)
    except UnicodeDecodeError:
        report.missing("The tag evidence is not readable text.")
        return None

    wanted = f"refs/tags/v{version}"
    found: dict[str, str] = {}
    for line in text.splitlines():
        parts = line.split()
        if len(parts) != 2 or parts[1] not in (wanted, f"{wanted}^{{}}"):
            continue
        sha, ref = parts
        if ref in found:
            report.conflict(f"The tag evidence lists {ref} more than once.")
        if not COMMIT_RE.fullmatch(sha):
            report.missing(f"The tag evidence has no full object ID for {ref}.")
            return None
        found[ref] = sha
    if wanted not in found:
        report.missing(f"The tag evidence has no line for {wanted}. A branch is not tag evidence.")
        return None
    # An annotated tag has a second line naming the commit it points at.
    return found.get(f"{wanted}^{{}}", found[wanted])


def check_release(report: Report, release: dict, version: str, asset_file: str | None) -> None:
    """Release metadata in the shape the GitHub REST API returns."""
    asset, tag = f"{PRODUCT}-{version}.zip", f"v{version}"
    for key, expected in (("tag_name", tag), ("draft", False), ("prerelease", False)):
        kind = bool if isinstance(expected, bool) else str
        value = report.field(release, key, kind, f"Release {key}")
        if value is not None:
            report.expect(f"Release {key}", value, expected)
    page = report.field(release, "html_url", str, "Release html_url")
    if page is not None:
        report.expect("Release page", page.casefold(), f"{RELEASE_PAGE}{tag}".casefold())

    listed = report.field(release, "assets", list, "Release assets")
    if listed is None:
        return
    assets = _names(listed, report, "The release")
    for name in sorted(assets):
        # The mirror's history takes the first ZIP with this prefix.
        if name != asset and name.startswith(f"{PRODUCT}-") and name.endswith(".zip"):
            report.conflict(f"The release also has {name} attached.")
    if asset not in assets:
        report.conflict(f"{asset} is not attached to the release.")
        return
    report.size("release asset", report.field(assets[asset], "size", int, "Release asset size"))
    digest = assets[asset].get("digest")
    if isinstance(digest, str) and digest.startswith("sha256:"):
        report.digest("release asset", digest.removeprefix("sha256:"))
    elif asset_file is None:
        report.missing("The release metadata has no SHA-256 digest. Save the asset and pass --asset.")


def check_manifest(report: Report, data: bytes | None, version: str) -> None:
    if data is None:
        return
    if data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        report.missing("The manifest was re-encoded as UTF-16. Save the response bytes as served.")
        return
    if len(data) > MANIFEST_LIMIT:
        report.conflict(f"The manifest is {len(data)} bytes. Clients read at most {MANIFEST_LIMIT}.")
    manifest = _object(report, data, "manifest")
    if manifest is None:
        return
    if manifest.get("channel") not in (None, "stable"):
        report.conflict("The manifest names a channel other than stable.")

    latest = report.field(manifest, "latest", dict, "Manifest latest")
    named = report.field(latest, "version", str, "Manifest latest.version")
    url = f"{DOWNLOAD_BASE}{PRODUCT}-{version}.zip"
    page = f"{RELEASE_PAGE}v{version}".casefold()

    if named is not None and not VERSION_RE.fullmatch(named):
        report.conflict(f"Manifest latest.version {named!r} is not X.Y.Z.")
    elif named is not None:
        order = tuple(map(int, named.split(".")))
        expected = tuple(map(int, version.split(".")))
        if order < expected:
            report.stale(f"The manifest still names {named}. {version} is not what clients are offered.")
        elif order > expected:
            report.superseded(f"The manifest names {named}. {version} is no longer what clients are offered.")
        else:
            download = report.field(latest, "download", dict, "Manifest latest.download")
            link = report.field(download, "url", str, "Manifest latest.download.url")
            if link is not None:
                report.expect("Manifest latest.download.url", link, url)
            notes = report.field(latest, "release_notes_url", str, "Manifest latest.release_notes_url")
            if notes is not None:
                report.expect("Manifest latest.release_notes_url", notes.casefold(), page)
            report.size("manifest latest", report.field(latest, "size_bytes", int, "Manifest latest.size_bytes"))
            report.size(
                "manifest download",
                report.field(download, "size_bytes", int, "Manifest latest.download.size_bytes"),
            )
            report.digest(
                "manifest download", report.field(download, "sha256", str, "Manifest latest.download.sha256")
            )

    channels = manifest.get("channels")
    stable = channels.get("stable") if isinstance(channels, dict) else None
    if stable is not None and stable != latest:
        report.info("Manifest channels.stable differs from latest. Stable clients read latest.")

    history = manifest.get("history")
    entries = [
        entry for entry in (history if isinstance(history, list) else [])
        if isinstance(entry, dict) and entry.get("version") == version
    ]
    if not entries:
        report.info(f"The manifest history has no entry for {version}.")
        return
    if len(entries) > 1:
        report.conflict(f"The manifest history lists {version} more than once.")
    entry = entries[0]
    report.expect("Manifest history url", entry.get("url"), url)
    if "release_notes_url" in entry:
        report.expect("Manifest history release_notes_url", str(entry["release_notes_url"]).casefold(), page)
    report.size("manifest history", report.field(entry, "size_bytes", int, "Manifest history size_bytes"))
    # Only the current release carries a digest in history.
    if "sha256" in entry:
        report.digest("manifest history", str(entry["sha256"]))


def check_archive(report: Report, path: str, version: str, recorded: tuple | None) -> None:
    """The one executable inside the downloaded ZIP."""
    wanted = f"{PRODUCT}-{version}.exe"
    try:
        with zipfile.ZipFile(path) as archive:
            entries = archive.infolist()
            names = [item.filename.replace("\\", "/") for item in entries]
            if len({name.casefold() for name in names}) != len(names):
                report.conflict("The downloaded ZIP has repeated entry names.")
                return
            executables = [name for name in names if name.casefold().endswith(".exe")]
            if executables != [wanted]:
                report.conflict(
                    f"The downloaded ZIP must hold exactly one executable, {wanted}. Found: {executables}."
                )
                return
            with archive.open(entries[names.index(wanted)]) as stream:
                found = _hash(stream)
    except (OSError, zipfile.BadZipFile, RuntimeError, NotImplementedError) as exc:
        report.conflict(f"The downloaded file is not a readable ZIP ({type(exc).__name__}).")
        return
    if recorded is None:
        report.info(f"{wanted} inside the ZIP is {found[0]} bytes, SHA-256 {found[1]}. No record to compare.")
    elif found == recorded:
        report.ok(f"{wanted} inside the ZIP matches the build record.")
    else:
        report.conflict(f"{wanted} inside the ZIP differs from the build record.")


def _file_evidence(report: Report, path: str | None, source: str) -> bool:
    if path is None:
        return False
    try:
        with open(path, "rb") as stream:
            size, digest = _hash(stream)
    except OSError as exc:
        report.missing(f"The {source} cannot be read ({type(exc).__name__}).")
        return False
    report.size(source, size)
    report.digest(source, digest)
    return True


def verify(
    version: str, *, record: str | None, release: str | None, tag_ref: str | None,
    manifest: str | None, download: str | None, asset: str | None,
) -> Report:
    """``record`` None means a release made before build records existed."""
    report = Report()
    commit = executable = None
    if record is None:
        report.missing("No build record: the release cannot be traced to a build.")
    else:
        data = _object(report, _read(report, record, "build record"), "build record")
        if data is not None:
            commit, executable = check_record(report, data, version)

    tagged = check_tag(report, _read(report, tag_ref, "tag evidence"), version)
    if tagged is not None:
        if commit is None:
            report.info(f"Tag v{version} resolves to {tagged}.")
        elif tagged == commit:
            report.ok(f"Tag v{version} resolves to the recorded commit {commit}.")
        else:
            report.conflict(
                f"Tag v{version} resolves to {tagged}, the record names {commit}. "
                "For an annotated tag, save its ^{} line too."
            )

    metadata = _object(report, _read(report, release, "release metadata"), "release metadata")
    if metadata is not None:
        check_release(report, metadata, version, asset)
    check_manifest(report, _read(report, manifest, "manifest"), version)
    if download is None:
        report.missing("No downloaded ZIP was given.")
    elif _file_evidence(report, download, "downloaded ZIP"):
        check_archive(report, download, version, executable)
    _file_evidence(report, asset, "release asset file")

    report.agree("size in bytes", report.sizes)
    report.agree("SHA-256", report.digests)
    report.info("Compared saved files only. Signatures were not verified, and this does not show what is hosted now.")
    return report


VERDICTS = {
    CONSISTENT: "[CONSISTENT] The saved evidence agrees.",
    CONFLICT: "[CONFLICT] The evidence disagrees. Change nothing until you know why.",
    INCOMPLETE: "[INCOMPLETE] Some evidence is missing, so this is not a full check.",
    STALE: "[STALE] The manifest is behind this release.",
    SUPERSEDED: "[SUPERSEDED] The manifest has moved past this release.",
}


def _version(value: str) -> str:
    if not VERSION_RE.fullmatch(value):
        raise argparse.ArgumentTypeError("expected X.Y.Z")
    return value


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="release_distribution.py", description="Offline release distribution checks.", allow_abbrev=False
    )
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser("verify", help="compare saved evidence about a release", allow_abbrev=False)
    check.add_argument("--version", type=_version, required=True)
    basis = check.add_mutually_exclusive_group(required=True)
    basis.add_argument("--record", help="BUS-Core-<version>.build.json")
    basis.add_argument(
        "--without-record", action="store_true", help="partial check of a release with no record; never succeeds"
    )
    check.add_argument("--tag-ref", help="saved git ls-remote lines for the tag")
    check.add_argument("--release", help="saved GitHub REST release JSON")
    check.add_argument("--manifest", help="saved manifest, byte for byte")
    check.add_argument("--download", help="ZIP saved from the manifest URL")
    check.add_argument("--asset", help="ZIP saved from the GitHub release")
    return parser


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(errors="backslashreplace")
    options = _parser().parse_args(argv)
    try:
        report = verify(
            options.version, record=options.record, release=options.release, tag_ref=options.tag_ref,
            manifest=options.manifest, download=options.download, asset=options.asset,
        )
    except Exception as exc:  # an unexpected failure must not read as a result
        print(f"[INCOMPLETE] The comparison could not be completed ({type(exc).__name__}: {exc}).")
        return INCOMPLETE
    print("\n".join(report.lines))
    print(VERDICTS[report.code])
    return report.code


if __name__ == "__main__":
    raise SystemExit(main())
