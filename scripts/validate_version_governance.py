# Copyright (C) 2025-2026 True Good Craft
# SPDX-License-Identifier: AGPL-3.0-or-later

from __future__ import annotations

import ast
import re
import sys
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
VERSION_FILE = REPO_ROOT / "core" / "version.py"
PYPROJECT_FILE = REPO_ROOT / "pyproject.toml"
SOT_FILE = REPO_ROOT / "SOT.md"
WIN_VERSION_FILE = REPO_ROOT / "scripts" / "_win_version_info.txt"

SEMVER_RE = re.compile(r"^[0-9]+\.[0-9]+\.[0-9]+$")
INTERNAL_RE = re.compile(r"^[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+$")


def read_version_constant(text: str, name: str) -> str:
    """Return the one double-quoted literal assigned to ``name``.

    The source is parsed, never imported or executed. Raises ValueError when the
    value is missing, assigned more than once or written in any other form.
    """
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError) as exc:
        raise ValueError(f"cannot read {name}: the file is not valid Python.") from exc

    targets = []
    imports = 0
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and node.id == name and not isinstance(node.ctx, ast.Load):
            targets.append(node)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            imports += sum((alias.asname or alias.name) in (name, "*") for alias in node.names)
    if not targets and not imports:
        raise ValueError(f"{name} is missing.")
    if len(targets) + imports > 1:
        raise ValueError(f"{name} is assigned more than once.")

    lines = text.split("\n")
    for node in tree.body:
        if isinstance(node, ast.Assign) and node.targets == targets:
            match = re.fullmatch(rf'{name}\s*=\s*"([^"]+)"\s*', lines[node.lineno - 1])
            if match:
                return match.group(1)
    raise ValueError(f'{name} must be a top-level line written as {name} = "...".')


def read_pyproject_version() -> str | None:
    import tomllib  # Python 3.11+. Kept local so the change-trace guard can import this module.

    data = tomllib.loads(PYPROJECT_FILE.read_text(encoding="utf-8"))
    project = data.get("project", {})
    version = project.get("version")
    return version if isinstance(version, str) else None


def read_sot_header_version() -> str | None:
    header_lines = SOT_FILE.read_text(encoding="utf-8").splitlines()[:8]
    for line in header_lines:
        match = re.search(r"\*\*Version:\*\*\s*v([0-9]+\.[0-9]+\.[0-9]+)\b", line)
        if match:
            return match.group(1)
    return None


def read_windows_version(label: str) -> str | None:
    text = WIN_VERSION_FILE.read_text(encoding="utf-8")
    match = re.search(rf"StringStruct\('{label}', '([^']+)'\)", text)
    return match.group(1) if match else None


def main() -> int:
    errors: list[str] = []

    constants: dict[str, str] = {}
    try:
        source = VERSION_FILE.read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        errors.append("core/version.py: file is missing.")
    except (OSError, UnicodeDecodeError) as exc:
        errors.append(f"core/version.py: file is unreadable ({type(exc).__name__}).")
    else:
        for name in ("VERSION", "INTERNAL_VERSION"):
            try:
                constants[name] = read_version_constant(source, name)
            except ValueError as exc:
                errors.append(f"core/version.py: {exc}")
    version = constants.get("VERSION")
    internal_version = constants.get("INTERNAL_VERSION")

    if version is not None and not SEMVER_RE.fullmatch(version):
        errors.append(
            f"core/version.py: VERSION must be strict SemVer X.Y.Z, found {version!r}."
        )

    if internal_version is not None:
        if not INTERNAL_RE.fullmatch(internal_version):
            errors.append(
                "core/version.py: INTERNAL_VERSION must be X.Y.Z.R, "
                f"found {internal_version!r}."
            )
        elif version is not None and internal_version.rsplit(".", 1)[0] != version:
            errors.append(
                f"core/version.py: INTERNAL_VERSION must be {version}.R to match VERSION, "
                f"found {internal_version!r}."
            )

    pyproject_version = read_pyproject_version()
    if pyproject_version is None:
        errors.append("pyproject.toml: failed to read [project].version.")
    elif version is not None and pyproject_version != version:
        errors.append(
            "pyproject.toml: [project].version must match core/version.py VERSION "
            f"({version}), found {pyproject_version}."
        )

    sot_version = read_sot_header_version()
    if sot_version is None:
        errors.append("SOT.md: failed to read the header Version field.")
    elif version is not None and sot_version != version:
        errors.append(
            f"SOT.md: header version must be v{version}, found v{sot_version}."
        )

    for label in ("FileVersion", "ProductVersion"):
        windows_version = read_windows_version(label)
        if windows_version is None:
            errors.append(f"scripts/_win_version_info.txt: failed to read {label}.")
        elif version is not None and windows_version != version:
            errors.append(
                "scripts/_win_version_info.txt: "
                f"{label} must match core/version.py VERSION ({version}), found {windows_version}."
            )

    if errors:
        print("Version governance validation failed.", file=sys.stderr)
        for error in errors:
            print(f"- {error}", file=sys.stderr)
        return 1

    print(
        "Version governance validation passed: "
        f"VERSION={version}, INTERNAL_VERSION={internal_version}."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())