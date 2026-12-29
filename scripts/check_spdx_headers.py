# Copyright (C) 2025-2026 True Good Craft
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Verify uniform AGPL-3.0-or-later SPDX and True Good Craft copyright headers."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXPECTED_SPDX = "SPDX-License-Identifier: AGPL-3.0-or-later"
FORBIDDEN_SNIPPETS = (
    "BUS Core Authors",
    "SPDX-License-Identifier: Apache-2.0",
)
SKIP_DIRS = {
    ".git",
    ".github",
    ".venv",
    "venv",
    ".tools",
    "__pycache__",
    ".pytest_cache",
    ".hypothesis",
    "node_modules",
    ".playwright-browsers",
    "dist",
    "build",
}
TARGET_EXTS = {".py", ".ps1", ".sh", ".js", ".css", ".html"}


def iter_repo_files() -> list[Path]:
    try:
        res = subprocess.run(
            ["git", "ls-files", "--cached", "--others", "--exclude-standard"],
            cwd=ROOT,
            check=True,
            capture_output=True,
            text=True,
        )
        candidates = [ROOT / rel for rel in res.stdout.splitlines() if rel.strip()]
    except (OSError, subprocess.CalledProcessError):
        candidates = [p for p in ROOT.rglob("*") if p.is_file()]

    out: list[Path] = []
    for p in sorted(candidates):
        if not p.exists() or not p.is_file():
            continue
        rel = p.relative_to(ROOT)
        if any(part in SKIP_DIRS or part.startswith(".gate-pytest") or part.startswith(".tmp") for part in rel.parts):
            continue
        if p.suffix.lower() in TARGET_EXTS:
            out.append(p)
    return out


def check_all() -> list[str]:
    problems: list[str] = []
    for path in iter_repo_files():
        rel = path.relative_to(ROOT).as_posix()
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            problems.append(f"{rel}: non-UTF-8 source file")
            continue

        head_lines = text.splitlines()[:12]
        head_text = "\n".join(head_lines)

        if EXPECTED_SPDX not in head_text:
            problems.append(f"{rel}: missing '{EXPECTED_SPDX}' in top header")
        if "copyright" not in head_text.lower() or "true good craft" not in head_text.lower():
            problems.append(f"{rel}: missing True Good Craft copyright notice in top header")

        if path.suffix.lower() == ".html":
            first_non_empty = next((ln.strip() for ln in head_lines if ln.strip()), "")
            if first_non_empty.lower().startswith("<!doctype") and "-->" not in head_text:
                problems.append(f"{rel}: unclosed HTML header comment")
        elif path.suffix.lower() == ".css":
            if "/*" in head_lines[0] and "*/" not in head_text:
                problems.append(f"{rel}: unclosed CSS header comment")

        if rel != "scripts/check_spdx_headers.py" and rel != "scripts/add_spdx_headers.py":
            header_scan = "\n".join(text.splitlines()[:30])
            for forbidden in FORBIDDEN_SNIPPETS:
                if forbidden.lower() in header_scan.lower():
                    problems.append(f"{rel}: contains retired header term '{forbidden}'")

    return problems


def main() -> int:
    problems = check_all()
    if problems:
        print("Missing or non-compliant SPDX/copyright headers:", file=sys.stderr)
        for item in problems:
            print(f" - {item}", file=sys.stderr)
        print("\nFix: run `python scripts/add_spdx_headers.py`.", file=sys.stderr)
        return 1
    print("All SPDX and copyright headers OK.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
