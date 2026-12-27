# Copyright (C) 2025-2026 True Good Craft
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Print a local verification plan. Never run its commands or change CI."""
from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[1]
# Unknown owners and critical production surfaces deliberately have no narrow rule.
DOCS = {
    "README.md": ("tests/test_runtime_entry_authority.py",),
    "license/PRIVACY.md": ("tests/test_packaged_document_truth.py",),
    "license/EULA.md": ("tests/test_packaged_document_truth.py",),
    "SOT.md": ("tests/test_packaged_document_truth.py", "tests/test_runtime_entry_authority.py",
               "tests/test_config_authority.py", "tests/test_auth_authority.py", "tests/test_version_drift.py"),
    "CHANGELOG.md": (), "CONTRIBUTING.md": (), "AGENTS.md": (), "SECURITY.md": (),
    "docs/TESTING_POLICY.md": (), "docs/windows-runbook.md": ("tests/test_runtime_entry_authority.py",),
    "docs/DATA_LIFECYCLE.md": ("tests/test_runtime_entry_authority.py",),
    "docs/TRANSPARENCY.md": ("tests/test_runtime_entry_authority.py",),
}
# (component, risk floor, owning tests)
OWNERS = {
    "core/retention.py": ("retention", 1, ("tests/test_retention.py",)),
    "core/runtime/windows_tray.py": ("tray", 1, ("tests/test_windows_tray.py",)),
    "core/ui/js/theme.js": ("theme", 2, ("tests/test_ui_router_security.py", "tests/test_managed_bus_link.py")),
    "core/ui/css/app.css": ("theme", 2, ("tests/test_ui_router_security.py", "tests/test_frontend_injection_security.py")),
    "core/ui/js/cards/vendors.js": ("contacts", 2, ("tests/test_contacts.py", "tests/test_ui_router_security.py")),
    "core/api/routes/vendors.py": ("contacts", 2, ("tests/test_contacts.py", "tests/api/test_system_state.py",
                                                  "tests/api/test_phase1_canonical_surface.py")),
    "core/api/schemas/vendors.py": ("contacts", 2, ("tests/test_contacts.py", "tests/api/test_system_state.py",
                                                   "tests/api/test_phase1_canonical_surface.py")),
}


def worktree_paths():
    paths = []
    for args in (["diff", "--no-ext-diff", "--no-renames", "--name-only", "-z", "HEAD", "--"],
                 ["ls-files", "--others", "--exclude-standard", "-z"]):
        result = subprocess.run(["git", *args], cwd=ROOT, check=True, capture_output=True)
        paths.extend(p.decode("utf-8") for p in result.stdout.split(b"\0") if p)
    return paths


def plan(paths, *, floor=0, internal_bump=False, root=ROOT):
    reasons, targets, components = set(), set(), set()
    risk = floor
    runtime = 0
    ui = False
    changed_tests = set()
    names = set()
    for raw in paths:
        path = PurePosixPath(raw.replace("\\", "/"))
        if not path.parts or ".." in path.parts or path.is_absolute() or ":" in raw:
            raise ValueError("Use repository-relative paths without traversal")
        names.add(path.as_posix())
    if internal_bump and "core/version.py" not in names:
        raise ValueError("--internal-bump requires core/version.py in scope")
    if not names:
        raise ValueError("No changes supplied. No verification result.")
    for name in sorted(names):
        if name == "core/version.py" and internal_bump:
            reasons.add("Caller confirmed only INTERNAL_VERSION changed")
        elif name in DOCS:
            targets.update(DOCS[name])
            reasons.add("Documentation: verify claims and links")
        elif name in OWNERS and (root / name).is_file():
            component, level, files = OWNERS[name]
            components.add(component)
            runtime += 1
            ui |= name.startswith("core/ui/")
            targets.update(files)
            risk = max(risk, level)
            reasons.add(f"{component}: T{level} minimum")
        elif (name.startswith("tests/") or name == "core/adapters/fs/test_provider_paths.py") and (
            PurePosixPath(name).match("test_*.py") and (root / name).is_file()
        ):
            changed_tests.add(name)
            targets.add(name)
            risk = max(risk, 1)
            reasons.add("Run changed tests")
        else:
            risk = 3
            reasons.add(f"Critical, deleted or unmapped: {name}")
    owners = {test for name in names if name in OWNERS for test in OWNERS[name][2]}
    if len(components) > 1 or runtime >= 4 or len(changed_tests) > 1 or (components and changed_tests - owners):
        risk = max(risk, 2)
        reasons.add("Multiple components, test files or broad runtime changes")
    if runtime > 10 or any(not (root / f).is_file() for f in targets):
        risk = 3
        reasons.add("Large change or missing test target")
    checks = []
    if targets or risk == 3:
        checks.append(["python", "-m", "pytest", "-q", *([] if risk == 3 else sorted(targets))])
    checks.append(["python", "scripts/validate_version_governance.py"])
    checks.append(["python", "scripts/validate_change_trace.py"])
    notes = ["Review the diff and raise the level for behavior or consumers missed by paths.",
             "Critical boundaries override this path estimate. Use --minimum T3 for those changes."]
    if "core/version.py" in names and internal_bump:
        notes.append("Verify that VERSION and version logic are unchanged. Otherwise select T3.")
    if ui:
        notes.append("Verify affected screens and interactions separately.")
    if risk == 3:
        notes.append("Apply T3 security, smoke and release checks where required by docs/TESTING_POLICY.md.")
    return {"level": f"T{risk}", "paths": sorted(names), "reasons": sorted(reasons),
            "commands": checks, "review": notes}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", nargs="*", help="All task-relative paths, including both ends of renames")
    parser.add_argument("--worktree", action="store_true", help="Include tracked and untracked changes against HEAD")
    parser.add_argument("--minimum", choices=("T0", "T1", "T2", "T3"), default="T0")
    parser.add_argument("--internal-bump", action="store_true", help="Confirm core/version.py changes only INTERNAL_VERSION")
    args = parser.parse_args()
    if args.worktree and args.internal_bump:
        parser.error("Use explicit paths after checking the internal revision diff")
    if args.worktree and args.paths:
        parser.error("Choose explicit paths or --worktree")
    try:
        result = plan(worktree_paths() if args.worktree else args.paths,
                      floor=int(args.minimum[1]), internal_bump=args.internal_bump)
    except (ValueError, OSError, subprocess.CalledProcessError) as exc:
        parser.error(f"Cannot determine scope. Review manually before testing. {exc}")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
