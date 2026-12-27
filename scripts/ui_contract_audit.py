# Copyright (C) 2025-2026 True Good Craft
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Static UI contract audit."""

import os
import re
import sys
from collections.abc import Mapping
from datetime import datetime, timezone
from pathlib import Path

_AUTH_CLIENT = "core/ui/js/auth.js"
_AUTH_ENDPOINTS = ("/auth/state", "/auth/setup-owner", "/auth/login", "/auth/logout", "/auth/me")


def containment_section(sources: Mapping[str, str]) -> tuple[list[str], int]:
    """Render the PowerShell containment rule from the complete UI source snapshot.

    Keys are repository-relative paths. Count failed endpoints, not matching lines.
    This checks exact quoted strings, not executable JavaScript semantics.
    """
    matches: dict[str, list[tuple[str, int, str]]] = {key: [] for key in _AUTH_ENDPOINTS}
    for name, text in sources.items():
        path = name.replace("\\", "/").removeprefix("./")
        for number, line in enumerate(text.splitlines(), 1):
            if "/auth/" not in line:
                continue
            for endpoint in _AUTH_ENDPOINTS:
                if f"'{endpoint}'" in line or f'"{endpoint}"' in line:
                    matches[endpoint].append((path, number, line))

    section = ["## Auth endpoint containment check", ""]
    failures = 0
    for endpoint, hits in matches.items():
        section.extend([f"### {endpoint} ({len(hits)} matches)", ""])
        if not hits:
            failures += 1
            section.extend(["**FAIL** - no exact auth endpoint string found.", ""])
            continue
        outside = [hit for hit in hits if hit[0] != _AUTH_CLIENT]
        if outside:
            failures += 1
            section.append(f"**FAIL** - auth endpoint string found outside {_AUTH_CLIENT}:")
        else:
            section.append(f"PASS - all matches contained in {_AUTH_CLIENT}")
        section.extend(["", "```text"])
        section.extend(f"{path}:{number}:{line}" for path, number, line in sorted(outside or hits))
        section.extend(["```", ""])
    return section, failures


_SCAN_ROOT = "core/ui/js"
_REPORT = "reports/ui_contract_audit.md"
_TOKEN_WRAPPER = "core/ui/js/token.js"
_CANONICAL_CLIENT = "core/ui/js/api/canonical.js"

_PAYLOAD_KEY_EXCLUDED = frozenset({_TOKEN_WRAPPER})
_MULTIPLIER_EXCLUDED = frozenset(
    {
        _TOKEN_WRAPPER,
        "core/ui/js/lib/units.js",
        "core/ui/js/utils/measurement.js",
        "core/ui/js/cards/inventory.js",
        "core/ui/js/cards/recipes.js",
    }
)

# (report title, summary group, pattern, excluded files)
_PATTERN_RULES = (
    ("Forbidden endpoint strings found: /api/", "endpoints", r"""['"]/api/""", frozenset()),
    ("Forbidden endpoint strings found: /ledger/", "endpoints", r"""['"]/ledger/""", frozenset()),
    ("Forbidden endpoint strings found: /manufacturing/", "endpoints", r"""['"]/manufacturing/""", frozenset()),
    (
        "Forbidden endpoint token patterns found",
        "endpoints",
        r"\bstock_in\b|manufacturing/run|ledger/movements",
        frozenset(),
    ),
    (
        "Forbidden payload keys found",
        "payload",
        r"\bqty\b\s*:|\bqty_base\b\s*:|\bquantity_int\b\s*:|\boutput_qty\b\s*:|\bqty_required\b\s*:",
        _PAYLOAD_KEY_EXCLUDED,
    ),
    (
        "Multiplier/base conversion logic found",
        "multiplier",
        r"\*1000\b|/1000\b|\bbaseQty\b|\bmultiplier\b",
        _MULTIPLIER_EXCLUDED,
    ),
    ("Finance suspicious legacy fields found", "finance", r"unit_cost_decimal", frozenset()),
)

_CANONICAL_ENDPOINTS = (
    "/app/stock/in",
    "/app/stock/out",
    "/app/purchase",
    "/app/ledger/history",
    "/app/manufacture",
)

_SUMMARY_LABELS = (
    ("endpoints", "Forbidden endpoint matches", "forbidden endpoints"),
    ("payload", "Forbidden payload-key matches", "forbidden payload keys"),
    ("multiplier", "Multiplier/base-conversion matches", "multiplier/base logic"),
    ("finance", "Finance legacy-field matches", "finance legacy fields"),
    ("canonical", "Canonical containment endpoint violations", "canonical containment violations"),
    ("auth", "Auth endpoint containment violations", "auth endpoint containment violations"),
)


def _raise(error: OSError) -> None:
    raise error


def read_sources(root: Path) -> dict[str, str]:
    """Read every file under the scan root. Any gap raises: a partial scan cannot pass."""
    scan_root = root / _SCAN_ROOT
    if not scan_root.is_dir():
        raise RuntimeError(f"source folder not found: {scan_root}")

    sources: dict[str, str] = {}
    for folder, subfolders, files in os.walk(scan_root, onerror=_raise):
        for name in subfolders:
            if os.path.islink(os.path.join(folder, name)):
                raise RuntimeError(f"linked folder is not scanned: {os.path.join(folder, name)}")
        for name in files:
            path = Path(folder, name)
            key = path.relative_to(root).as_posix()
            try:
                sources[key] = path.read_text(encoding="utf-8-sig")
            except UnicodeDecodeError as error:
                raise RuntimeError(f"source is not UTF-8: {key}") from error

    if not sources:
        raise RuntimeError(f"no source files found in: {scan_root}")
    return dict(sorted(sources.items()))


def _find(sources: Mapping[str, str], matches, excluded=frozenset()) -> list[tuple[str, int, str]]:
    return sorted(
        (path, number, line)
        for path, text in sources.items()
        if path not in excluded
        for number, line in enumerate(text.splitlines(), 1)
        if matches(line)
    )


def _block(hits: list[tuple[str, int, str]]) -> list[str]:
    return ["```text", *(f"{path}:{number}:{line}" for path, number, line in hits), "```", ""]


def build_report(sources: Mapping[str, str], root: str, timestamp: str) -> tuple[list[str], dict[str, int]]:
    """Return the report lines and the violation count for each summary group."""
    # The containment component takes the complete snapshot, before any exclusion.
    auth_lines, auth_failures = containment_section(sources)
    counts = {group: 0 for group, _, _ in _SUMMARY_LABELS}
    counts["auth"] = auth_failures

    findings: list[str] = []
    for title, group, pattern, excluded in _PATTERN_RULES:
        hits = _find(sources, re.compile(pattern).search, excluded)
        counts[group] += len(hits)
        findings.extend([f"## {title} ({len(hits)})", ""])
        findings.extend(_block(hits) if hits else ["No matches.", ""])

    findings.extend(["## Canonical endpoint containment check", ""])
    for endpoint in _CANONICAL_ENDPOINTS:
        quoted = (f"'{endpoint}'", f'"{endpoint}"')
        hits = _find(sources, lambda line: any(text in line for text in quoted))
        findings.extend([f"""### ["\\']{endpoint}["\\'] ({len(hits)} matches)""", ""])
        if not hits:
            findings.extend(["No matches found.", ""])
            continue
        outside = [hit for hit in hits if hit[0] not in (_CANONICAL_CLIENT, _TOKEN_WRAPPER)]
        if outside:
            counts["canonical"] += 1
            findings.extend(["**FAIL** - found outside canonical client:", ""])
        else:
            findings.extend(
                [
                    f"PASS - all matches contained in {_CANONICAL_CLIENT} "
                    f"or the documented {_TOKEN_WRAPPER} compatibility wrapper",
                    "",
                ]
            )
        findings.extend(_block(outside or hits))

    status = "FAIL" if any(counts.values()) else "PASS"
    report = [
        "# UI Contract Audit Report",
        "",
        f"- Timestamp (UTC): {timestamp}",
        f"- Repo: {root}",
        "- Search tool: python",
        f"- Overall status: **{status}**",
        "",
        "## Rules",
        "",
        "```text",
        *(f"{title}: {pattern}" for title, _, pattern, _ in _PATTERN_RULES),
        f"Canonical endpoint containment (exact quoted string): {' '.join(_CANONICAL_ENDPOINTS)}",
        f"Auth endpoint containment (exact quoted string): {' '.join(_AUTH_ENDPOINTS)}",
        "```",
        "",
        "## Guard Scope Notes",
        "",
        "- Forbidden endpoint and canonical containment checks are exact quoted endpoint searches.",
        "- Payload-key and multiplier/base searches remain active. The payload-key search excludes only "
        "`token.js`. The multiplier/base search excludes the whole files `token.js`, `lib/units.js`, "
        "`utils/measurement.js`, `cards/inventory.js` and `cards/recipes.js`; new matches elsewhere fail the audit.",
        "- Auth endpoint checks require `/auth/*` strings to live in `core/ui/js/auth.js`, keeping auth UI "
        "screens behind the small auth client instead of ad hoc endpoints.",
        "",
        *findings,
        *auth_lines,
        "## Summary",
        "",
        *(f"- {label}: {counts[group]}" for group, label, _ in _SUMMARY_LABELS),
        f"- Final result: **{status}**",
    ]
    return report, counts


def _write_report(path: Path, lines: list[str]) -> None:
    """Replace the report in one step, so a failed write cannot leave half of one."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    try:
        temporary.write_text("\n".join(lines) + "\n", encoding="utf-8")
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def main() -> int:
    """Audit the repository this file belongs to. 0 pass, 1 findings, 2 could not run."""
    try:
        for stream in (sys.stdout, sys.stderr):
            stream.reconfigure(errors="replace")
        root = Path(__file__).resolve().parents[1]
        report_path = root / _REPORT
        timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        lines, counts = build_report(read_sources(root), str(root), timestamp)
        _write_report(report_path, lines)

        status = "FAIL" if any(counts.values()) else "PASS"
        print(f"UI contract audit: {status}")
        for group, _, label in _SUMMARY_LABELS:
            print(f"  {label}: {counts[group]}")
        print(f"  report: {report_path}")
        sys.stdout.flush()
        return 1 if status == "FAIL" else 0
    except BaseException as error:  # An uncaught error would exit 1, which means findings.
        print(f"UI contract audit could not run: {type(error).__name__}: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
