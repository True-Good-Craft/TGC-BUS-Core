# Copyright (C) 2025-2026 True Good Craft
# SPDX-License-Identifier: AGPL-3.0-or-later

from __future__ import annotations

import json
import logging
import ntpath
import os
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Any, Dict, Iterable, List

logger = logging.getLogger(__name__)

_REPO_ROOT = Path(__file__).resolve().parents[2]
_FORBIDDEN_DOT_SEGMENTS = frozenset(
    {
        ".agents",
        ".aws",
        ".config",
        ".docker",
        ".git",
        ".github",
        ".gnupg",
        ".kube",
        ".local",
        ".npm",
        ".pypirc",
        ".ssh",
        ".tools",
        ".venv",
    }
)
_REPO_PROTECTED_CHILDREN = (
    "build",
    "config",
    "core",
    "dist",
    "docs",
    "fuzz",
    "license",
    "migrations",
    "plugins",
    "plugins_user",
    "scripts",
    "tgc",
)
_POSIX_SYSTEM_PREFIXES = (
    "/bin",
    "/boot",
    "/dev",
    "/etc",
    "/lib",
    "/lib64",
    "/proc",
    "/root",
    "/sbin",
    "/sys",
    "/usr",
    "/var/lib",
    "/var/log",
    "/var/run",
    "/var/spool",
)
_DEFAULT_STATE: Dict[str, Any] = {
    "enabled": {"drive": True, "local": True, "notion": False, "smb": False},
    "local_roots": [],
    "drive_includes": {
        "include_my_drive": False,
        "my_drive_root_id": "",
        "include_shared_drives": False,
    },
}

_STATE: Dict[str, Any] = dict(_DEFAULT_STATE)


def _cfg_file() -> Path:
    configured_home = os.environ.get("BUSCORE_HOME")
    if configured_home:
        cfg_dir = Path(configured_home).expanduser().resolve(strict=False)
    else:
        cfg_dir = Path(os.environ.get("LOCALAPPDATA", ".")) / "BUSCore"
    cfg_dir.mkdir(parents=True, exist_ok=True)
    return cfg_dir / "settings_reader.json"


def _is_same_or_subpath(candidate: Path, protected: Path) -> bool:
    try:
        candidate.relative_to(protected)
        return True
    except ValueError:
        return False


def _overlaps_protected(candidate: Path, protected: Path) -> bool:
    """True when candidate is inside protected OR is an ancestor of protected."""
    return _is_same_or_subpath(candidate, protected) or _is_same_or_subpath(protected, candidate)


def _protected_runtime_paths() -> list[Path]:
    paths: list[Path] = []
    for env_name, suffix in (
        ("BUSCORE_HOME", None),
        ("LOCALAPPDATA", "BUSCore"),
        ("APPDATA", None),
        ("SystemRoot", None),
        ("WINDIR", None),
        ("ProgramFiles", None),
        ("ProgramFiles(x86)", None),
        ("ProgramData", None),
    ):
        raw_env = os.environ.get(env_name, "").strip()
        if raw_env:
            base = Path(raw_env).expanduser()
            target = base / suffix if suffix else base
            paths.append(target.resolve(strict=False))

    try:
        from core.config import paths as cfg_paths

        for attr in ("APP_ROOT", "BUS_ROOT", "APP_DIR", "DATA_DIR", "EXPORTS_DIR", "JOURNALS_DIR"):
            val = getattr(cfg_paths, attr, None)
            if val is not None:
                paths.append(Path(val).resolve(strict=False))
    except Exception:  # Optional runtime import fallback during early bootstrap.
        pass

    return paths


def _checked_root_path(path_value: Any) -> Path:
    if not isinstance(path_value, (str, Path)):
        raise ValueError("local_root_invalid")
    raw = str(path_value).strip()
    if not raw or "\x00" in raw or any(0xD800 <= ord(ch) <= 0xDFFF for ch in raw):
        raise ValueError("local_root_invalid")
    if raw.startswith(("~", "~/", "~\\", "\\\\?\\", "\\\\.\\", "\\\\", "//")):
        raise ValueError("local_root_forbidden")

    drive, tail = ntpath.splitdrive(raw)
    is_win_style = bool(drive) or "\\" in raw
    if drive and not tail.startswith(("\\", "/")):
        raise ValueError("local_root_invalid")

    split_parts = [part for part in raw.replace("\\", "/").split("/") if part not in ("", ".")]
    if any(part == ".." for part in split_parts):
        raise ValueError("local_root_forbidden")
    lowered_parts = [part.lower() for part in split_parts]
    if any(part in _FORBIDDEN_DOT_SEGMENTS for part in lowered_parts):
        raise ValueError("local_root_forbidden")

    pure = PureWindowsPath(raw) if is_win_style else PurePosixPath(raw)
    if not pure.is_absolute():
        raise ValueError("local_root_must_be_absolute")

    # Enforce cross-platform lexical system-directory denylists even in synthetic tests.
    normalized_slash = "/" + "/".join(lowered_parts)
    if is_win_style:
        win_parts = lowered_parts[1:] if drive else lowered_parts
        if not win_parts:
            raise ValueError("local_root_forbidden")
        top = win_parts[0]
        if top in {"windows", "program files", "program files (x86)", "programdata", "$recycle.bin", "system volume information"}:
            raise ValueError("local_root_forbidden")
        if "start menu" in win_parts or ("appdata" in win_parts and "roaming" in win_parts):
            raise ValueError("local_root_forbidden")
        if top == "users" and len(win_parts) <= 2:
            raise ValueError("local_root_forbidden")
    else:
        if normalized_slash == "/" or normalized_slash in {"/home", "/users"}:
            raise ValueError("local_root_forbidden")
        for prefix in _POSIX_SYSTEM_PREFIXES:
            if normalized_slash == prefix or normalized_slash.startswith(prefix + "/"):
                raise ValueError("local_root_forbidden")

    # Only native absolute paths can be local roots. Build from a fixed
    # filesystem anchor and individual leaf names, never a supplied prefix.
    if os.name == "nt":
        anchors = {letter + ":": Path(letter + ":\\") for letter in "ABCDEFGHIJKLMNOPQRSTUVWXYZ"}
        anchor = anchors.get(drive.upper())
        if anchor is None:
            raise ValueError("local_root_forbidden")
    else:
        if is_win_style or pure.anchor != "/":
            raise ValueError("local_root_forbidden")
        anchor = Path("/")

    candidate = anchor
    for part in pure.parts[1:]:
        leaf = os.path.basename(part)
        if not leaf or leaf != part or leaf in {".", ".."}:
            raise ValueError("local_root_forbidden")
        if os.name == "nt" and (":" in leaf or leaf.endswith((" ", ".")) or PureWindowsPath(leaf).is_reserved()):
            raise ValueError("local_root_forbidden")
        candidate = candidate / leaf
    return candidate


def validate_allowed_local_root(path_value: Any) -> str:
    candidate = _checked_root_path(path_value)
    try:
        resolved = candidate.resolve(strict=False)
    except (OSError, RuntimeError) as exc:
        raise ValueError("local_root_invalid") from exc
    # Apply the same folder rules to the actual destination of links/junctions.
    _checked_root_path(resolved)
    if resolved == resolved.parent:
        raise ValueError("local_root_forbidden")

    try:
        home_resolved = Path.home().resolve(strict=False)
        if resolved == home_resolved or _is_same_or_subpath(home_resolved, resolved):
            raise ValueError("local_root_forbidden")
    except RuntimeError:  # Optional home resolution fallback on headless accounts.
        pass

    repo_resolved = _REPO_ROOT.resolve(strict=False)
    if resolved == repo_resolved or _is_same_or_subpath(repo_resolved, resolved):
        raise ValueError("local_root_forbidden")
    for child in _REPO_PROTECTED_CHILDREN:
        protected_child = (repo_resolved / child).resolve(strict=False)
        if _overlaps_protected(resolved, protected_child):
            raise ValueError("local_root_forbidden")

    for protected in _protected_runtime_paths():
        if _overlaps_protected(resolved, protected):
            raise ValueError("local_root_forbidden")

    return str(resolved)


def is_safe_local_root(path_value: Any) -> bool:
    try:
        validate_allowed_local_root(path_value)
        return True
    except ValueError:
        return False


def _sanitize_roots(roots: Iterable[Any]) -> List[str]:
    safe: List[str] = []
    for item in roots or []:
        try:
            validated = validate_allowed_local_root(item)
        except ValueError as exc:
            logger.warning("Ignoring saved local root %r: %s", item, exc)
            continue
        if validated not in safe:
            safe.append(validated)
    return safe


def _load_file() -> Dict[str, Any]:
    cfg_file = _cfg_file()
    if cfg_file.exists():
        try:
            loaded = json.loads(cfg_file.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                merged = dict(_DEFAULT_STATE | loaded)
                merged["local_roots"] = _sanitize_roots(merged.get("local_roots") or [])
                return merged
        except Exception:  # Compatibility fallback: missing/corrupt reader config uses defaults.
            pass
    return {
        "enabled": dict(_DEFAULT_STATE["enabled"]),
        "local_roots": [],
        "drive_includes": dict(_DEFAULT_STATE["drive_includes"]),
    }


def load_settings() -> Dict[str, Any]:
    global _STATE
    _STATE = _load_file()
    return dict(_STATE)


def save_settings(s: Dict[str, Any]) -> None:
    global _STATE
    current = _load_file()
    incoming = dict(s or {})
    if "local_roots" in incoming:
        raw_roots = incoming["local_roots"]
        if not isinstance(raw_roots, list):
            raise ValueError("local_root_invalid")
        incoming["local_roots"] = [validate_allowed_local_root(r) for r in raw_roots]
    _STATE = dict(current | incoming)
    _cfg_file().write_text(json.dumps(_STATE, indent=2), encoding="utf-8")


def get_allowed_local_roots() -> List[str]:
    return _sanitize_roots(load_settings().get("local_roots", []))


def set_allowed_local_roots(roots: List[str]) -> None:
    if not isinstance(roots, list):
        raise ValueError("local_root_invalid")
    validated: List[str] = []
    for root in roots:
        norm = validate_allowed_local_root(root)
        if norm not in validated:
            validated.append(norm)
    save_settings({"local_roots": validated})


# Initialize at import
load_settings()
