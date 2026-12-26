# Copyright (C) 2025-2026 True Good Craft
# SPDX-License-Identifier: AGPL-3.0-or-later

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path, PurePosixPath

from validate_version_governance import INTERNAL_RE, read_version_constant


REPO_ROOT = Path(__file__).resolve().parents[1]
EXCLUDED_FILES = {
    "CHANGELOG.md",
    "SOT.md",
    "README.md",
    "01_SYSTEM_MAP.md",
    "02_API_AND_UI_CONTRACT_MAP.md",
    "03_DATA_CONFIG_AND_STATE_MODEL.md",
    "04_SECURITY_TRUST_AND_OPERATIONS.md",
    "05_RELEASE_UPDATE_AND_DEPLOYMENT_FLOW.md",
    "API_CONTRACT.md",
}
DOC_ONLY_ROOTS = {"docs", "license"}
CONTROL_EXTENSIONS = {".py", ".ps1", ".yml", ".yaml", ".toml", ".spec", ".js", ".html", ".css"}
CONTROL_PREFIXES = ("core/", "scripts/", ".github/workflows/")
VERSION_PATH = "core/version.py"


def git(*args: str) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(["git", *args], cwd=REPO_ROOT, capture_output=True, check=False)


def git_output(*args: str) -> bytes:
    result = git(*args)
    if result.returncode != 0:
        stderr = result.stderr.decode("utf-8", "replace").strip() or "git command failed"
        raise RuntimeError(f"git {' '.join(args)} failed: {stderr}")
    return result.stdout


def run_git(*args: str) -> list[str]:
    output = git_output(*args).decode("utf-8", "replace")
    return [line.strip() for line in output.splitlines() if line.strip()]


def normalize_paths(paths: list[str]) -> list[str]:
    normalized = set()
    for path in paths:
        candidate = path.replace("\\", "/")
        if candidate.startswith("./"):
            candidate = candidate[2:]
        if candidate:
            normalized.add(candidate)
    return sorted(normalized)


def resolve_merge_base(base_ref: str) -> str:
    try:
        commit = run_git("rev-parse", "--verify", f"{base_ref}^{{commit}}")[0]
    except RuntimeError as exc:
        raise RuntimeError(f"invalid base ref {base_ref!r}. {exc}") from exc
    result = git("merge-base", commit, "HEAD")
    if result.returncode == 1:
        raise RuntimeError(f"no merge base between {base_ref!r} and HEAD.")
    if result.returncode != 0:
        stderr = result.stderr.decode("utf-8", "replace").strip()
        raise RuntimeError(f"git merge-base failed: {stderr}")
    return result.stdout.decode("ascii").strip()


def collect_changed_files(merge_base: str | None) -> list[str]:
    # --no-renames lists both the old and the new path of a move.
    if merge_base:
        return normalize_paths(
            run_git("diff", "--no-renames", "--name-only", merge_base, "HEAD", "--")
        )

    changed = set(run_git("diff", "--no-renames", "--name-only", "HEAD", "--"))
    changed.update(run_git("ls-files", "--others", "--exclude-standard"))
    return normalize_paths(list(changed))


def read_committed_version_file(revision: str) -> str:
    # ls-tree establishes absence, so a failed read is never reported as a missing file.
    if not run_git("ls-tree", revision, "--", VERSION_PATH):
        raise ValueError(f"{VERSION_PATH} does not exist.")
    try:
        return git_output("cat-file", "blob", f"{revision}:{VERSION_PATH}").decode("utf-8-sig")
    except (RuntimeError, UnicodeDecodeError) as exc:
        raise ValueError(f"{VERSION_PATH} is unreadable. {exc}") from exc


def read_worktree_version_file() -> str:
    try:
        return (REPO_ROOT / VERSION_PATH).read_text(encoding="utf-8-sig")
    except FileNotFoundError as exc:
        raise ValueError(f"{VERSION_PATH} does not exist.") from exc
    except (OSError, UnicodeDecodeError) as exc:
        raise ValueError(f"{VERSION_PATH} is unreadable ({type(exc).__name__}).") from exc


def parse_revision(source: str) -> tuple[str, tuple[int, ...]]:
    value = read_version_constant(source, "INTERNAL_VERSION")
    if not INTERNAL_RE.fullmatch(value):
        raise ValueError(f"INTERNAL_VERSION must be X.Y.Z.R, found {value!r}.")
    return value, tuple(int(part) for part in value.split("."))


def check_revision(merge_base: str | None) -> tuple[list[str], str]:
    """Require a valid candidate revision greater than the baseline revision.

    Returns the errors and, when there are none, a "before to after" summary.
    """
    errors: list[str] = []
    before = after = None
    before_label = f"merge base {merge_base[:12]}" if merge_base else "HEAD"
    after_label = "HEAD" if merge_base else "working tree"

    try:
        before = parse_revision(read_committed_version_file(merge_base or "HEAD"))
    except ValueError as exc:
        errors.append(
            f"Baseline ({before_label}): {exc} A baseline without a readable revision "
            "needs an explicit owner exception."
        )

    try:
        source = (
            read_committed_version_file("HEAD") if merge_base else read_worktree_version_file()
        )
        after = parse_revision(source)
        version = read_version_constant(source, "VERSION")
        if after[0].rsplit(".", 1)[0] != version:
            errors.append(
                f"Candidate ({after_label}): INTERNAL_VERSION must be {version}.R "
                f"to match VERSION, found {after[0]!r}."
            )
    except ValueError as exc:
        errors.append(f"Candidate ({after_label}): {exc}")

    if before and after and after[1] <= before[1]:
        errors.append(
            f"INTERNAL_VERSION must be greater than {before[0]} ({before_label}), "
            f"found {after[0]} ({after_label})."
        )
    summary = f"{before[0]} to {after[0]}" if before and after and not errors else ""
    return errors, summary


def is_doc_only(path: str) -> bool:
    if path in EXCLUDED_FILES:
        return True
    parts = PurePosixPath(path).parts
    return bool(parts) and parts[0] in DOC_ONLY_ROOTS


def is_control_surface(path: str) -> bool:
    if is_doc_only(path):
        return False
    if path == "launcher.py":
        return True
    if path.startswith(CONTROL_PREFIXES):
        return True
    return PurePosixPath(path).suffix.lower() in CONTROL_EXTENSIONS


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Enforce changelog/version traceability for control-surface changes."
    )
    parser.add_argument(
        "--base-ref",
        help="Optional git base ref or commit. When provided, validates the diff from base-ref to HEAD.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    try:
        merge_base = resolve_merge_base(args.base_ref) if args.base_ref else None
        changed_files = collect_changed_files(merge_base)
        control_files = [path for path in changed_files if is_control_surface(path)]
        if not control_files:
            scope = f" relative to {args.base_ref}...HEAD" if args.base_ref else " relative to HEAD"
            print(f"No code/control-surface changes detected{scope}.")
            return 0
        errors, summary = check_revision(merge_base)
    except RuntimeError as exc:
        print(f"Change-trace validation failed: {exc}", file=sys.stderr)
        return 1

    if "CHANGELOG.md" not in changed_files:
        errors.insert(0, "CHANGELOG.md must be updated in the same diff.")

    if errors:
        print("Version governance violation.", file=sys.stderr)
        print("Code/control surfaces changed:", file=sys.stderr)
        for path in control_files:
            print(f"- {path}", file=sys.stderr)
        print("This repository requires traceability for meaningful repo changes:", file=sys.stderr)
        for error in errors:
            print(f"- {error}", file=sys.stderr)
        return 1

    print(
        "Change-trace validation passed: CHANGELOG.md is updated and "
        f"INTERNAL_VERSION advances from {summary}."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())