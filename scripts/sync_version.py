# Copyright (C) 2025-2026 True Good Craft
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Check, preview or apply the public mirrors of core/version.py VERSION.

``check`` and ``preview`` never write. ``apply`` rewrites only stale values in the four
mirror files listed in SOT.md section 3. It never writes core/version.py and it neither
chooses nor approves a version. VERSION is parsed, never imported or executed, and must be
three numbers from 0 to 65535 without leading zeros.

Exit codes: 0 success; 1 ``check`` found a stale field; 2 could not evaluate (or bad usage)
and nothing was written; 3 ``apply`` failed, see the message for the state of the files.
"""
from __future__ import annotations

import argparse
import difflib
import os
import re
import stat
import sys
import tempfile
import tomllib
from dataclasses import dataclass
from pathlib import Path

from validate_version_governance import read_version_constant

ROOT = Path(__file__).resolve().parents[1]
SOURCE = "core/version.py"
PYPROJECT = "pyproject.toml"
SOT = "SOT.md"
WINDOWS = "scripts/_win_version_info.txt"
SHELL = "core/ui/shell.html"
TARGETS = (PYPROJECT, SOT, WINDOWS, SHELL)

PART = r"(0|[1-9][0-9]*)"
VERSION_RE = re.compile(rf"{PART}\.{PART}\.{PART}")
TEXT_VERSION = r"([0-9]+\.[0-9]+\.[0-9]+)"


@dataclass(frozen=True)
class Field:
    path: str
    name: str
    anchor: str  # must occur exactly once
    value: str  # must match directly after the anchor; groups are the values to replace
    form: str  # shown when the field cannot be read


def _tuple_field(name: str) -> Field:
    numbers = r"[ \t]*,[ \t]*".join([PART] * 4)
    return Field(
        WINDOWS, name, rf"\b{name}[ \t]*=", rf"[ \t]*\([ \t]*{numbers}[ \t]*\)", f"{name}=(X, Y, Z, 0)"
    )


def _string_field(name: str) -> Field:
    return Field(
        WINDOWS,
        name,
        rf"StringStruct\([ \t]*'{name}'[ \t]*,",
        rf"[ \t]*'{TEXT_VERSION}'[ \t]*\)",
        f"StringStruct('{name}', 'X.Y.Z')",
    )


def _asset_field(name: str, attribute: str, url: str) -> Field:
    return Field(
        SHELL,
        f"{name} token",
        rf'(?<![-\w]){attribute}="{re.escape(url)}(?=[?"])',
        rf'\?v=buscore-{TEXT_VERSION}"',
        f'{attribute}="{url}?v=buscore-X.Y.Z"',
    )


# Report order. PYPROJECT and SOT anchors are searched only in their own section.
FIELDS = (
    Field(
        PYPROJECT,
        "project.version",
        r"^version[ \t]*=",
        rf'[ \t]*"{TEXT_VERSION}"[ \t]*(?=#|\r|\n|$)',
        'version = "X.Y.Z" in [project]',
    ),
    Field(
        SOT,
        "header version",
        r"\*\*Version:\*\*",
        rf"[ \t]*v{TEXT_VERSION}(?=[ \t\r\n]|$)",
        "**Version:** vX.Y.Z in the first 8 lines",
    ),
    _tuple_field("filevers"),
    _tuple_field("prodvers"),
    _string_field("FileVersion"),
    _string_field("ProductVersion"),
    _asset_field("app.css", "href", "/ui/css/app.css"),
    _asset_field("app.js", "src", "/ui/app.js"),
)


class SyncError(Exception):
    """The mirrors cannot be evaluated. Nothing has been written."""

    def __init__(self, problems: list[str]) -> None:
        super().__init__("\n".join(problems))
        self.problems = problems


class ApplyError(Exception):
    """Writing failed. The message states which files need review."""


class _Changed(Exception):
    pass


@dataclass(frozen=True)
class Finding:
    path: str
    line: int
    name: str
    found: str
    expected: str

    def __str__(self) -> str:
        return f"{self.path}:{self.line} {self.name}: found {self.found}, expected {self.expected}"


@dataclass(frozen=True)
class Plan:
    version: str
    source: bytes
    findings: tuple[Finding, ...]
    changes: dict[str, tuple[bytes, bytes]]  # stale files only: (current, planned)


def _read(root: Path, relative: str, encoding: str = "utf-8") -> tuple[bytes, str]:
    path = root / relative
    if path.is_symlink() or not path.is_file():
        raise SyncError([f"{relative}: missing or not a regular file."])
    try:
        data = path.read_bytes()
        return data, data.decode(encoding)
    except UnicodeDecodeError:
        raise SyncError([f"{relative}: not valid UTF-8."]) from None
    except OSError as exc:
        raise SyncError([f"{relative}: unreadable ({type(exc).__name__})."]) from None


def _read_version(root: Path) -> tuple[bytes, str]:
    data, text = _read(root, SOURCE, "utf-8-sig")
    try:
        version = read_version_constant(text, "VERSION")
    except ValueError as exc:
        raise SyncError([f"{SOURCE}: {exc}"]) from None
    match = VERSION_RE.fullmatch(version)
    if not match or any(int(part) > 65535 for part in match.groups()):
        raise SyncError(
            [
                f"{SOURCE}: VERSION {version!r} cannot be synchronized. Use three numbers "
                "from 0 to 65535 without leading zeros."
            ]
        )
    return data, version


def _search_range(relative: str, text: str) -> tuple[int, int]:
    if relative == SOT:
        return 0, len("".join(text.splitlines(keepends=True)[:8]))
    if relative == PYPROJECT:
        headers = list(re.finditer(r"^\ufeff?\[project\][ \t]*(?:#.*)?\r?$", text, re.MULTILINE))
        if len(headers) != 1:
            return 0, 0
        following = re.compile(r"^\[", re.MULTILINE).search(text, headers[0].end())
        return headers[0].end(), following.start() if following else len(text)
    return 0, len(text)


def _project_table(text: str) -> dict:
    try:
        return tomllib.loads(text.removeprefix("\ufeff"))
    except tomllib.TOMLDecodeError:
        raise SyncError([f"{PYPROJECT}: not valid TOML."]) from None


def _evaluate(texts: dict[str, str], version: str) -> tuple[list[Finding], dict[str, list]]:
    """Locate every field in every file, or raise SyncError listing all that cannot be read."""
    parts = version.split(".")
    findings: list[Finding] = []
    edits: dict[str, list[tuple[int, int, str]]] = {}
    problems: list[str] = []
    for item in FIELDS:
        if item.path not in texts:
            continue
        text = texts[item.path]
        start, end = _search_range(item.path, text)
        anchors = list(re.compile(item.anchor, re.MULTILINE).finditer(text[:end], start))
        if len(anchors) != 1:
            state = "not found" if not anchors else f"found {len(anchors)} times"
            problems.append(f"{item.path} {item.name}: {state}. Expected exactly one {item.form}.")
            continue
        line = text.count("\n", 0, anchors[0].start()) + 1
        match = re.compile(item.value).match(text[:end], anchors[0].end())
        if not match:
            problems.append(f"{item.path}:{line} {item.name}: unreadable value. Expected {item.form}.")
            continue
        if match.re.groups == 4:
            wanted = [*parts, "0"]
            found = f"({', '.join(match.groups())})"
            expected = f"({', '.join(wanted)})"
        else:
            wanted = [version]
            found, expected = match.group(1), version
        stale = [
            (*match.span(number), value)
            for number, value in enumerate(wanted, 1)
            if match.group(number) != value
        ]
        if stale:
            findings.append(Finding(item.path, line, item.name, found, expected))
            edits.setdefault(item.path, []).extend(stale)
    if problems:
        raise SyncError(problems)
    return findings, edits


def _replace_spans(text: str, edits: list[tuple[int, int, str]]) -> str:
    for start, end, value in sorted(edits, reverse=True):
        text = text[:start] + value + text[end:]
    return text


def build_plan(root: Path) -> Plan:
    """Read every input and work out the new bytes. Writes nothing."""
    source, version = _read_version(root)
    originals: dict[str, bytes] = {}
    texts: dict[str, str] = {}
    problems: list[str] = []
    for relative in TARGETS:
        try:
            originals[relative], texts[relative] = _read(root, relative)
        except SyncError as exc:
            problems.extend(exc.problems)
    project = None
    if PYPROJECT in texts:
        try:
            project = _project_table(texts[PYPROJECT])
        except SyncError as exc:
            problems.extend(exc.problems)
            del texts[PYPROJECT]
    try:
        findings, edits = _evaluate(texts, version)
    except SyncError as exc:
        problems.extend(exc.problems)
    if problems:
        raise SyncError(problems)

    planned = {relative: _replace_spans(texts[relative], spans) for relative, spans in edits.items()}

    # Self-check the planned content before anything can be written.
    remaining, _ = _evaluate({**texts, **planned}, version)
    after = _project_table(planned.get(PYPROJECT, texts[PYPROJECT]))
    table = project.get("project")
    if remaining or not isinstance(table, dict) or after != {**project, "project": {**table, "version": version}}:
        raise SyncError(["The planned changes failed their self-check. Edit the mirrors by hand."])

    changes = {
        relative: (originals[relative], planned[relative].encode("utf-8"))
        for relative in TARGETS
        if relative in planned
    }
    return Plan(version, source, tuple(findings), changes)


def _discard(temporary: Path) -> None:
    try:
        try:
            temporary.unlink(missing_ok=True)
        except PermissionError:  # Windows refuses to delete a read-only file.
            temporary.chmod(stat.S_IWRITE | stat.S_IREAD)
            temporary.unlink(missing_ok=True)
    except OSError:
        print(f"Could not delete temporary file {temporary}. Delete it by hand.", file=sys.stderr)


def _stage(target: Path, data: bytes) -> Path:
    """Write ``data`` to a temporary file beside ``target`` with the target's file mode."""
    mode = stat.S_IMODE(target.stat().st_mode)
    handle, name = tempfile.mkstemp(dir=target.parent, prefix=".sync_version-", suffix=".tmp")
    temporary = Path(name)
    try:
        with os.fdopen(handle, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temporary, mode)
    except BaseException:
        _discard(temporary)
        raise
    return temporary


def _require_unchanged(root: Path, relative: str, expected: bytes) -> None:
    path = root / relative
    if path.is_symlink() or path.read_bytes() != expected:
        raise _Changed(f"{relative} changed after it was read")


def _restore(root: Path, plan: Plan, replaced: list[str]) -> list[str]:
    """Put back replaced files that still hold exactly what apply wrote."""
    unresolved: list[str] = []
    for relative in reversed(replaced):
        current, planned = plan.changes[relative]
        target = root / relative
        temporary = None
        try:
            temporary = _stage(target, current)
            if target.is_symlink() or target.read_bytes() != planned:
                unresolved.append(f"{relative}: edited after apply wrote it, so it was left as found.")
                continue
            os.replace(temporary, target)
            temporary = None
        except OSError as exc:
            unresolved.append(f"{relative}: could not be restored ({type(exc).__name__}).")
        finally:
            if temporary:
                _discard(temporary)
    return unresolved


def apply_plan(root: Path, plan: Plan) -> None:
    """Replace the stale files, or restore what was replaced and raise ApplyError."""
    staged: dict[str, Path] = {}
    replaced: list[str] = []
    relative = ""
    try:
        for relative, (_, planned) in plan.changes.items():
            staged[relative] = _stage(root / relative, planned)
        for relative, (current, _) in plan.changes.items():
            _require_unchanged(root, relative, current)
        for relative, (current, _) in plan.changes.items():
            _require_unchanged(root, SOURCE, plan.source)
            _require_unchanged(root, relative, current)
            os.replace(staged[relative], root / relative)
            del staged[relative]
            replaced.append(relative)
    except (_Changed, OSError) as exc:
        reason = str(exc) if isinstance(exc, _Changed) else f"{relative}: {type(exc).__name__}: {exc.strerror or exc}"
        unresolved = _restore(root, plan, replaced)
        if unresolved:
            outcome = "These files need review:\n" + "\n".join(f"- {entry}" for entry in unresolved)
        else:
            outcome = "No file was left changed by this run."
        raise ApplyError(f"apply failed: {reason}.\n{outcome}\nRun check, then apply again.") from None
    finally:
        for temporary in staged.values():
            _discard(temporary)


def render_diff(plan: Plan) -> str:
    lines: list[str] = []
    for relative, (current, planned) in plan.changes.items():
        lines.extend(
            difflib.unified_diff(
                current.decode("utf-8").splitlines(),
                planned.decode("utf-8").splitlines(),
                f"a/{relative}",
                f"b/{relative}",
                n=0,
                lineterm="",
            )
        )
    return "\n".join(lines)


def _emit(text: str) -> None:
    try:
        print(text)
    except UnicodeEncodeError:  # A narrow console encoding must not abort a preview.
        encoding = sys.stdout.encoding or "ascii"
        print(text.encode(encoding, "backslashreplace").decode(encoding))


def main(argv: list[str] | None = None, root: Path | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="sync_version.py",
        description="Synchronize the public version mirrors with core/version.py VERSION.",
        allow_abbrev=False,
    )
    parser.add_argument(
        "mode",
        choices=("check", "preview", "apply"),
        help="check: report stale fields; preview: show the diff; apply: write it",
    )
    mode = parser.parse_args(argv).mode
    root = root or ROOT

    try:
        plan = build_plan(root)
    except SyncError as exc:
        print("Version sync cannot run. Nothing was written.", file=sys.stderr)
        for problem in exc.problems:
            print(f"- {problem}", file=sys.stderr)
        return 2

    in_sync = f"{len(FIELDS)} fields match VERSION {plan.version}."
    if mode == "preview":
        if plan.changes:
            _emit(render_diff(plan))
        return 0
    if mode == "check":
        if not plan.findings:
            print(f"In sync: {in_sync}")
            return 0
        for finding in plan.findings:
            _emit(str(finding))
        print(
            f"{len(plan.findings)} of {len(FIELDS)} fields differ from VERSION {plan.version}. "
            "Run preview to see the change."
        )
        return 1

    if not plan.changes:
        print(f"Nothing to change: {in_sync}")
        return 0
    try:
        apply_plan(root, plan)
    except ApplyError as exc:
        print(exc, file=sys.stderr)
        return 3
    for finding in plan.findings:
        _emit(str(finding))
    print(f"Updated {len(plan.findings)} fields to VERSION {plan.version} in: {', '.join(plan.changes)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
