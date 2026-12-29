# Copyright (C) 2025-2026 True Good Craft
# SPDX-License-Identifier: AGPL-3.0-or-later

from __future__ import annotations

import ntpath
import os
import shutil
from pathlib import Path
from typing import Any, Dict, List

try:
    from send2trash import send2trash
except Exception as _e:
    def send2trash(_path: str):
        raise RuntimeError("Send2Trash is not installed. Install with: python -m pip install Send2Trash==1.8.2") from _e

from .model import ActionKind, Plan
from core.reader.ids import rid_to_path
from core.settings.reader_state import get_allowed_local_roots, is_safe_local_root
from core.utils.pathsafe import PathSafetyError, resolve_path_under_roots


def _ensure_parent(path: str):
    os.makedirs(os.path.dirname(path), exist_ok=True)


def _same_volume(a: str, b: str) -> bool:
    try:
        return os.path.splitdrive(a)[0].lower() == os.path.splitdrive(b)[0].lower()
    except Exception:
        return False


def _move(src: str, dst: str):
    _ensure_parent(dst)
    if _same_volume(src, dst):
        os.replace(src, dst)
    else:
        shutil.move(src, dst)


def _copy(src: str, dst: str):
    _ensure_parent(dst)
    if os.path.isdir(src):
        shutil.copytree(src, dst)
    else:
        shutil.copy2(src, dst)


def _delete(path: str):
    if os.path.exists(path):
        send2trash(path)


def _validate_child_name(name: str) -> str:
    cleaned = str(name or "").strip()
    if (
        not cleaned
        or cleaned in {".", ".."}
        or "\x00" in cleaned
        or "/" in cleaned
        or "\\" in cleaned
        or ":" in cleaned
        or bool(ntpath.splitdrive(cleaned)[0])
    ):
        raise ValueError("invalid_dst_name")
    return cleaned


def _resolve_plan_path(raw_path: str | Path, allowed_roots: List[Path], label: str) -> str:
    try:
        resolved = resolve_path_under_roots(raw_path, allowed_roots)
    except PathSafetyError as exc:
        raise ValueError(f"out_of_scope: {label}") from exc
    return str(resolved)


def commit_local(plan: Plan) -> Dict[str, Any]:
    results: List[Dict[str, Any]] = []
    roots = [r for r in get_allowed_local_roots() if is_safe_local_root(r)]
    allowed_root_paths = [Path(r) for r in roots]

    for a in plan.actions:
        try:
            src = a.meta.get("src_path")
            dst = a.meta.get("dst_path")
            parent = a.meta.get("dst_parent_path")

            if getattr(a, "src_id", None):
                src = rid_to_path(a.src_id, roots)
            if getattr(a, "dst_parent_id", None):
                parent = rid_to_path(a.dst_parent_id, roots)

            if parent:
                parent = _resolve_plan_path(parent, allowed_root_paths, "dst_parent")

            if not dst and parent:
                raw_name = a.meta.get("dst_name") or a.dst_name
                if raw_name:
                    safe_name = _validate_child_name(str(raw_name))
                    dst = _resolve_plan_path(Path(parent) / safe_name, allowed_root_paths, "dst")

            if src:
                if Path(src).is_symlink():
                    # Check symlink target as well as link location stays confined.
                    _resolve_plan_path(Path(src).resolve(strict=False), allowed_root_paths, "src")
                src = _resolve_plan_path(src, allowed_root_paths, "src")
            if dst:
                dst = _resolve_plan_path(dst, allowed_root_paths, "dst")

            if a.kind == ActionKind.DELETE:
                if not src:
                    raise ValueError("DELETE requires meta.src_path")
                _delete(src)
            elif a.kind in (ActionKind.MOVE, ActionKind.RENAME):
                if not (src and dst):
                    raise ValueError("MOVE/RENAME require src_path and dst_path/dst_*")
                _move(src, dst)
            elif a.kind == ActionKind.COPY:
                if not (src and dst):
                    raise ValueError("COPY requires src_path and dst_path/dst_*")
                _copy(src, dst)
            else:
                raise ValueError(f"Unsupported action kind: {a.kind}")
            results.append({"action_id": a.id, "status": "ok"})
        except Exception as e:  # pragma: no cover - error paths
            results.append({"action_id": a.id, "status": "error", "error": str(e)})
    return {"ok": all(r["status"] == "ok" for r in results), "results": results}
