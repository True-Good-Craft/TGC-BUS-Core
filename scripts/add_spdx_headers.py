# Copyright (C) 2025-2026 True Good Craft
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Apply and normalize AGPL-3.0-or-later SPDX headers across first-party code files."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPDX_ID = "AGPL-3.0-or-later"
COPYRIGHT_LINE = "Copyright (C) 2025-2026 True Good Craft"
SPDX_LINE = f"SPDX-License-Identifier: {SPDX_ID}"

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

_AUTHORS_RE = re.compile(r"Copyright\s*\([cC]\)\s*(?:\d{4}(?:\s*-\s*\d{4})?\s+)?BUS Core Authors")
_POLYFORM_LINE_RE = re.compile(
    r"^\s*(?:#|//|/\*|<!--).*(?:PolyForm-Noncommercial|polyformproject\.org|/core/LICENSE).*$",
    re.IGNORECASE,
)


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


def _detect_newline(text: str) -> str:
    return "\r\n" if "\r\n" in text else "\n"


def _format_header(ext: str, nl: str) -> str:
    if ext in {".py", ".ps1", ".sh"}:
        return f"# {COPYRIGHT_LINE}{nl}# {SPDX_LINE}{nl}"
    if ext == ".js":
        return f"// {COPYRIGHT_LINE}{nl}// {SPDX_LINE}{nl}"
    if ext == ".css":
        return f"/* {COPYRIGHT_LINE} | {SPDX_LINE} */{nl}"
    if ext == ".html":
        return f"<!-- {COPYRIGHT_LINE} | {SPDX_LINE} -->{nl}"
    raise ValueError(f"Unsupported extension: {ext}")


def _ensure_copyright_line(head_lines: list[str], ext: str) -> list[str]:
    has_copy = any("true good craft" in ln.lower() and "copyright" in ln.lower() for ln in head_lines)
    if has_copy:
        return head_lines
    for idx, ln in enumerate(head_lines):
        if "SPDX-License-Identifier:" in ln:
            if ext in {".py", ".ps1", ".sh"}:
                return head_lines[:idx] + [f"# {COPYRIGHT_LINE}"] + head_lines[idx:]
            if ext == ".js":
                if ln.strip().startswith("/*"):
                    head_lines[idx] = f"// {COPYRIGHT_LINE}\n// {SPDX_LINE}"
                    return head_lines
                return head_lines[:idx] + [f"// {COPYRIGHT_LINE}"] + head_lines[idx:]
            if ext == ".css":
                head_lines[idx] = f"/* {COPYRIGHT_LINE} | {SPDX_LINE} */"
                return head_lines
            if ext == ".html":
                head_lines[idx] = f"<!-- {COPYRIGHT_LINE} | {SPDX_LINE} -->"
                return head_lines
    return head_lines


def process_text(text: str, ext: str) -> str:
    nl = _detect_newline(text)
    normalized = text.replace("\r\n", "\n")
    lines = normalized.split("\n")

    cleaned_lines: list[str] = []
    mutated_existing = False
    for idx, ln in enumerate(lines):
        if idx < 30 and _POLYFORM_LINE_RE.match(ln):
            mutated_existing = True
            continue
        if idx < 15:
            new_ln = _AUTHORS_RE.sub(COPYRIGHT_LINE, ln)
            if new_ln != ln:
                mutated_existing = True
                ln = new_ln
        cleaned_lines.append(ln)
    lines = cleaned_lines

    head_window = "\n".join(lines[:10])
    if f"SPDX-License-Identifier: {SPDX_ID}" in head_window:
        updated_head = _ensure_copyright_line(lines[:10], ext)
        if updated_head == lines[:10] and not mutated_existing:
            return text
        result = "\n".join(updated_head + lines[10:])
        return result.replace("\n", nl)

    header = _format_header(ext, "\n").rstrip("\n")
    insert_at = 0
    if lines and lines[0].startswith("#!") and ext in {".py", ".sh"}:
        insert_at = 1
        if len(lines) > 1 and "coding" in lines[1]:
            insert_at = 2
    elif lines and ext == ".py" and "coding" in lines[0]:
        insert_at = 1
    elif lines and ext == ".html" and lines[0].lstrip().lower().startswith("<!doctype"):
        insert_at = 1

    prefix = lines[:insert_at]
    rest = lines[insert_at:]
    if rest and rest[0].strip() != "" and ext != ".html":
        new_lines = prefix + [header, ""] + rest
    else:
        new_lines = prefix + [header] + rest
    return "\n".join(new_lines).replace("\n", nl)


def main() -> int:
    changed = 0
    for path in iter_repo_files():
        raw = path.read_bytes()
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            continue
        updated = process_text(text, path.suffix.lower())
        if updated != text:
            path.write_bytes(updated.encode("utf-8"))
            changed += 1
    print(f"SPDX headers synchronized ({changed} files updated).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
