# Copyright (C) 2025-2026 True Good Craft
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Collect third-party notices for the files a Windows onefile build ships.

Reads the PyInstaller tables of a finished build, finds the component that owns
each packed file, and copies that component's locally installed or supplied
licence and notice files byte for byte into a new folder. It works offline and
writes only that folder. It reports what it cannot find; it never writes or
infers licence text, and a complete result is not a legal conclusion.

``--check-sources`` needs no build: it checks the supplied texts against the
interpreter and the build lock, so a missing or stale input shows before the
build. The check of the finished build stays the authority on what shipped.
"""

from __future__ import annotations

import argparse
import ast
import base64
import csv
import fnmatch
import hashlib
import json
import platform
import re
import shutil
import sys
import sysconfig
from email.parser import HeaderParser
from pathlib import Path, PurePosixPath


MANIFEST_NAME = "MANIFEST.json"
INDEX_NAME = "NOTICES.md"
SHIPPED_TABLES = ("PKG-00.toc", "PYZ-00.toc")
NOTICE_NAME = re.compile(r"licen[cs]e|copying|notice|copyright|authors", re.IGNORECASE)
CODE_SUFFIXES = {".py", ".pyc", ".pyi", ".pyd", ".so", ".dll", ".exe"}
# The bootloader is part of every PyInstaller executable.
ALWAYS_SHIPPED = ("pyinstaller",)


class NoticeError(Exception):
    """The inputs cannot be read at all."""


def _canonical(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _safe(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9._+-]", "_", text)


def _relative(path: Path, base: Path) -> PurePosixPath | None:
    """path below base, ignoring case on Windows."""
    try:
        return PurePosixPath(path.resolve().relative_to(base.resolve()).as_posix())
    except ValueError:
        return None


def read_shipped(build_dir: Path) -> list[tuple[str, str, str]]:
    """(name, source path, kind) for everything packed into the executable."""
    rows: list[tuple[str, str, str]] = []

    def walk(value: object) -> None:
        if not isinstance(value, (list, tuple)):
            return
        if len(value) == 3 and all(isinstance(item, str) for item in value) and value[2].isupper():
            rows.append(tuple(value))
            return
        for item in value:
            walk(item)

    for table in SHIPPED_TABLES:
        path = build_dir / table
        try:
            walk(ast.literal_eval(path.read_text(encoding="utf-8")))
        except (OSError, SyntaxError, ValueError) as exc:
            raise NoticeError(f"Cannot read build table {table}: {type(exc).__name__}") from exc
    if not rows:
        raise NoticeError("The build tables list no packed files.")
    return rows


class Distribution:
    def __init__(self, dist_info: Path, site: Path) -> None:
        self.base = dist_info.parent
        metadata = HeaderParser().parsestr((dist_info / "METADATA").read_text(encoding="utf-8", errors="replace"))
        self.name = _canonical(metadata["Name"] or dist_info.name)
        self.version = metadata["Version"] or ""
        self.licence = _declared_licence(metadata)
        # A dist-info below another package describes a copy that package vendors.
        nested = _relative(self.base, site)
        self.vendored_in = nested.parts[0] if nested is not None and nested.parts else None
        with (dist_info / "RECORD").open(encoding="utf-8", newline="") as handle:
            self.record = {row[0]: (row[1] if len(row) > 1 else "") for row in csv.reader(handle) if row}

    @property
    def folder(self) -> str:
        prefix = f"{self.vendored_in}-vendor-" if self.vendored_in else ""
        return _safe(f"{prefix}{self.name}-{self.version}")


def _declared_licence(metadata) -> str | None:
    if metadata["License-Expression"]:
        return metadata["License-Expression"].strip()
    classifiers = [value.split("::")[-1].strip() for value in metadata.get_all("Classifier", [])
                   if value.startswith("License ::")]
    if classifiers:
        return "; ".join(sorted(classifiers))
    text = (metadata["License"] or "").strip()
    return text.splitlines()[0][:100] if text else None


def installed_distributions(site_dirs: list[Path]) -> list[tuple[Distribution, Path]]:
    found = []
    for site in site_dirs:
        for dist_info in sorted(site.rglob("*.dist-info")):
            if (dist_info / "METADATA").is_file() and (dist_info / "RECORD").is_file():
                found.append((Distribution(dist_info, site), site))
    return found


def _locked_versions(lock: Path) -> dict[str, str]:
    pins = re.findall(r"^([A-Za-z0-9][A-Za-z0-9_.-]*)==([^\s\\;]+)", lock.read_text(encoding="utf-8"), re.MULTILINE)
    return {_canonical(name): version for name, version in pins}


class Collection:
    def __init__(self) -> None:
        self.components: list[dict] = []
        self.problems: list[dict] = []
        self.files: dict[str, bytes] = {}

    def problem(self, component: str, kind: str, detail: str) -> None:
        entry = {"component": component, "kind": kind, "detail": detail}
        if entry not in self.problems:
            self.problems.append(entry)

    def add(self, folder: str, documents: list[tuple[str, bytes]]) -> list[dict]:
        """Store (source label, bytes) pairs; identical texts are stored once."""
        by_digest: dict[str, dict] = {}
        used: set[str] = set()
        for label, data in documents:
            digest = _sha256(data)
            if digest in by_digest:
                by_digest[digest]["sources"].append(label)
                continue
            name = _safe(re.sub(r"^.*\.dist-info/(licenses/)?", "", label).replace("/", "_"))
            candidate, number = name, 1
            while candidate.casefold() in used:
                number += 1
                candidate = f"{number}_{name}"
            used.add(candidate.casefold())
            path = f"{folder}/{candidate}"
            self.files[path] = data
            by_digest[digest] = {"path": path, "sha256": digest, "sources": [label]}
        return sorted(by_digest.values(), key=lambda item: item["path"])


def _notice_documents(dist: Distribution, collection: Collection) -> list[tuple[str, bytes]]:
    wanted = []
    for name, digest in dist.record.items():
        path = PurePosixPath(name)
        if path.is_absolute() or ".." in path.parts or "_vendor" in path.parts:
            continue  # vendored copies are separate components
        licence_folder = len(path.parts) > 2 and path.parts[0].endswith(".dist-info") and path.parts[1] == "licenses"
        named = path.suffix.lower() not in CODE_SUFFIXES and NOTICE_NAME.search(path.name)
        if licence_folder or named:
            wanted.append((not licence_folder, name, digest))
    documents = []
    for _, name, digest in sorted(wanted):
        try:
            data = (dist.base / name).read_bytes()
        except OSError:
            collection.problem(dist.folder, "missing", f"installed file list names {name}, which is absent")
            continue
        algorithm, _, expected = digest.partition("=")
        if algorithm == "sha256" and expected:
            actual = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).decode().rstrip("=")
            if actual != expected:
                collection.problem(dist.folder, "altered", f"{name} differs from the installed file list")
                continue
        documents.append((name, data))
    return documents


def _expected_version(rule: dict, *, locked: dict[str, str], python_version: str, upx_available: bool) -> set[str]:
    """The versions a build from this interpreter and lock would ask this rule for."""
    versions = set()
    if rule.get("files"):
        versions.add(python_version)
    versions.update(locked[name] for name in rule.get("distributions", []) if name in locked)
    if rule.get("tool") and upx_available:
        versions.add(python_version)
    return versions


def _supplied_documents(
    rule: dict, versions: set[str], folder: Path, collection: Collection
) -> tuple[list[tuple[str, bytes]], list[str]]:
    """The supplied texts usable for these versions, and where each came from."""
    identifier = rule["id"]
    documents, origins = [], []
    for supplied in rule.get("supplied", []):
        label = supplied.get("path", "")
        if supplied.get("for_version") not in versions:
            collection.problem(identifier, "mismatched",
                               f"{label} was supplied for {supplied.get('for_version')}, "
                               f"the build uses {', '.join(sorted(versions))}")
            continue
        if _relative(folder / label, folder) is None:
            collection.problem(identifier, "mismatched", f"{label} is outside the sources folder")
            continue
        try:
            data = (folder / label).read_bytes()
        except OSError:
            collection.problem(identifier, "missing", f"supplied file {label} is absent")
            continue
        if _sha256(data) != str(supplied.get("sha256", "")).lower() or not supplied.get("origin"):
            collection.problem(identifier, "mismatched", f"{label} lacks its recorded hash or origin")
            continue
        documents.append((supplied.get("label") or PurePosixPath(label).name, data))
        origins.append(supplied["origin"])
    return documents, origins


def check_sources(
    *,
    sources_path: Path,
    lock_path: Path,
    python_version: str,
    upx_available: bool,
    python_base: Path | None,
) -> tuple[list[dict], list[dict]]:
    """Problems and unconfirmed items visible before a build, without writing anything.

    python_base is None where the interpreter is not a Windows installation, whose
    LICENSE.txt is the only one that carries the sections rules refer to.
    """
    try:
        sources = json.loads(sources_path.read_text(encoding="utf-8"))
        rules = sources["components"]
        locked = _locked_versions(lock_path)
    except (OSError, ValueError, KeyError) as exc:
        raise NoticeError(f"Cannot read the notice sources or lock file: {exc}") from exc

    collection = Collection()
    cpython_text = b""
    if python_base is not None:
        try:
            cpython_text = (python_base / "LICENSE.txt").read_bytes()
        except OSError:
            collection.problem("cpython", "missing", "LICENSE.txt is absent from the Python installation")
    checked = set()
    for rule in rules:
        versions = _expected_version(rule, locked=locked, python_version=python_version,
                                     upx_available=upx_available)
        if not versions:
            for name in rule.get("distributions", []):
                collection.problem(rule["id"], "missing", f"the build lock does not pin {name}")
            continue
        checked.add(rule["id"])
        marker = rule.get("cpython_marker")
        if marker:
            if cpython_text and marker.encode() not in cpython_text:
                collection.problem(rule["id"], "missing", f"the Python LICENSE.txt has no '{marker}' section")
            continue
        found = len(collection.problems)
        documents, _ = _supplied_documents(rule, versions, sources_path.parent, collection)
        if not documents and len(collection.problems) == found:
            collection.problem(rule["id"], "missing", f"no notice text supplied for {rule['name']}")
    unconfirmed = [item for item in sources.get("unconfirmed", []) if item["component"] in checked]
    return collection.problems, unconfirmed


def _attribute(rows, *, root, build_dir, site_dirs, python_base, owners, rules, collection):
    """Which distributions and which rule components the packed files come from."""
    shipped: dict[str, Distribution] = {}
    triggered: dict[str, set[str]] = {}
    runtime = False

    def use(dist: Distribution) -> None:
        shipped[dist.folder] = dist

    for name, source, kind in rows:
        if kind in ("OPTION", "PYZ") or source in ("", "-"):
            continue
        path = Path(source)
        base_name = path.name.lower()
        matched = False
        for rule in rules:
            if any(fnmatch.fnmatch(base_name, pattern.lower()) for pattern in rule.get("files", [])):
                triggered.setdefault(rule["id"], set())
                matched = True

        site = next((s for s in site_dirs if _relative(path, s) is not None), None)
        if site is not None:
            owner = owners.get(str(path.resolve()).lower())
            if owner is None:
                collection.problem(base_name, "unattributed", "no installed distribution lists this packed file")
            else:
                use(owner)
            continue
        if _relative(path, build_dir) is not None:
            if base_name == "base_library.zip" or name == "struct":
                runtime = True
            elif name.startswith(("pyimod", "pyiboot", "pyi_")):
                continue  # PyInstaller's own bootstrap code, always listed
            else:
                collection.problem(base_name, "unattributed", "generated file of unknown origin")
            continue
        below = _relative(path, python_base)
        if below is not None and "site-packages" not in below.parts:
            runtime = True
            if base_name.endswith(".dll") and not matched and not fnmatch.fnmatch(base_name, "python3*.dll"):
                collection.problem(base_name, "unattributed", "no notice rule covers this library")
            continue
        if _relative(path, root) is not None and below is None:
            continue  # project files
        if not matched:
            collection.problem(base_name, "unattributed", "packed from outside the known locations")
    return shipped, triggered, runtime


def collect(
    *,
    build_dir: Path,
    root: Path,
    sources_path: Path,
    lock_path: Path,
    site_dirs: list[Path],
    python_base: Path,
    python_version: str,
    upx_available: bool,
) -> tuple[dict, dict[str, bytes]]:
    """Return the manifest and the bytes of every file the notice folder holds."""
    try:
        sources = json.loads(sources_path.read_text(encoding="utf-8"))
        rules = sources["components"]
        locked = _locked_versions(lock_path)
    except (OSError, ValueError, KeyError) as exc:
        raise NoticeError(f"Cannot read the notice sources or lock file: {exc}") from exc

    collection = Collection()
    installed = installed_distributions(site_dirs)
    owners: dict[str, Distribution] = {}
    # Deeper bases last, so a vendored copy owns its own files.
    for dist, _ in sorted(installed, key=lambda item: len(item[0].base.parts)):
        for name in dist.record:
            owners[str((dist.base / name).resolve()).lower()] = dist

    rows = read_shipped(build_dir)
    shipped, triggered, runtime = _attribute(
        rows, root=root, build_dir=build_dir, site_dirs=site_dirs, python_base=python_base,
        owners=owners, rules=rules, collection=collection,
    )
    for required in ALWAYS_SHIPPED:
        dist = next((d for d, _ in installed if d.name == required and not d.vendored_in), None)
        if dist is None:
            collection.problem(required, "missing", "not installed, but its bootloader is in every build")
        else:
            shipped[dist.folder] = dist

    not_locked = []
    for folder, dist in sorted(shipped.items()):
        in_lock = None
        if not dist.vendored_in:
            pinned = locked.get(dist.name)
            in_lock = pinned == dist.version
            if pinned is None:
                not_locked.append(f"{dist.name} {dist.version}")
            elif pinned != dist.version:
                collection.problem(folder, "mismatched", f"installed {dist.version}, lock pins {pinned}")
        files = collection.add(folder, _notice_documents(dist, collection))
        if not files:
            collection.problem(folder, "missing", "no licence or notice file is installed with it")
        collection.components.append({
            "name": dist.name, "version": dist.version,
            "kind": "vendored" if dist.vendored_in else "distribution",
            "vendored_in": dist.vendored_in, "in_build_lock": in_lock,
            "declared_licence": dist.licence, "files": files,
        })

    cpython_folder = _safe(f"cpython-{python_version}")
    cpython_text = b""
    if runtime:
        try:
            cpython_text = (python_base / "LICENSE.txt").read_bytes()
        except OSError:
            collection.problem(cpython_folder, "missing", "LICENSE.txt is absent from the Python installation")
        files = collection.add(cpython_folder, [("LICENSE.txt", cpython_text)]) if cpython_text else []
        collection.components.append({
            "name": "cpython", "version": python_version, "kind": "runtime", "files": files,
        })

    for rule in rules:
        identifier = rule["id"]
        versions = set()
        if identifier in triggered:
            versions.add(python_version)
        versions.update(d.version for d in shipped.values()
                        if not d.vendored_in and d.name in rule.get("distributions", []))
        if rule.get("tool") and upx_available:
            versions.add(python_version)
        if not versions:
            continue
        entry = {"name": identifier, "title": rule["name"], "kind": "component", "files": []}
        if rule.get("upstream_version"):
            entry["upstream_version"] = rule["upstream_version"]
        marker = rule.get("cpython_marker")
        if marker:
            if marker.encode() in cpython_text:
                entry["covered_by"] = f"{cpython_folder}/LICENSE.txt"
            else:
                collection.problem(identifier, "missing", f"the Python LICENSE.txt has no '{marker}' section")
        else:
            documents, origins = _supplied_documents(rule, versions, sources_path.parent, collection)
            if origins:
                entry["origins"] = sorted(set(origins))
            entry["files"] = collection.add(_safe(identifier), documents)
            if not entry["files"]:
                collection.problem(identifier, "missing", f"no notice text supplied for {rule['name']}")
        collection.components.append(entry)

    manifest = {
        "schema": 1,
        "complete": not collection.problems,
        "python_version": python_version,
        "components": sorted(collection.components, key=lambda c: (c["kind"], c["name"], c.get("version", ""))),
        "not_in_build_lock": sorted(not_locked),
        "problems": sorted(collection.problems, key=lambda p: (p["component"], p["kind"], p["detail"])),
        "unresolved_provenance": sources.get("unresolved_provenance", []),
        "unconfirmed": [item for item in sources.get("unconfirmed", [])
                        if item["component"] in {c["name"] for c in collection.components}],
    }
    return manifest, collection.files


def render_index(manifest: dict) -> str:
    lines = [
        "# Third-party notices for this Windows build",
        "",
        "Generated from the files packed into the executable. The licence and notice texts are copied unchanged",
        "into the folders named below. This list is not a statement of legal completeness.",
        "",
        "| Component | Version | Declared licence | Texts |",
        "| --- | --- | --- | --- |",
    ]
    for component in manifest["components"]:
        texts = ", ".join(item["path"] for item in component["files"]) or component.get("covered_by", "not available")
        name = component.get("title", component["name"])
        if component.get("vendored_in"):
            name = f"{name} (vendored in {component['vendored_in']})"
        version = component.get("version") or component.get("upstream_version", "")
        lines.append(f"| {name} | {version} | "
                     f"{(component.get('declared_licence') or '').replace('|', '/')} | {texts} |")
    collected = [c for c in manifest["components"] if c["kind"] == "component" and c["files"]]
    if collected:
        lines += ["", "## What each collected text belongs to", ""]
        lines += [f"- {item['path']}: {', '.join(item['sources'])}" for c in collected for item in c["files"]]
    for title, entries in (
        ("Unconfirmed evidence", [f"{u['component']}: {u['detail']}" for u in manifest["unconfirmed"]]),
        ("Shipped but not pinned by the build lock", manifest["not_in_build_lock"]),
        ("Unresolved provenance", manifest["unresolved_provenance"]),
        ("Missing or mismatched evidence",
         [f"{p['component']}: {p['kind']}: {p['detail']}" for p in manifest["problems"]]),
    ):
        if entries:
            lines += ["", f"## {title}", ""] + [f"- {entry}" for entry in entries]
    return "\n".join(lines) + "\n"


def write(out: Path, manifest: dict, files: dict[str, bytes]) -> None:
    if out.exists() and any(out.iterdir()):
        raise NoticeError("The output folder is not empty.")
    for name, data in sorted(files.items()):
        target = out / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    out.mkdir(parents=True, exist_ok=True)
    (out / INDEX_NAME).write_bytes(render_index(manifest).encode("utf-8"))
    (out / MANIFEST_NAME).write_bytes((json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode("utf-8"))


def _parser() -> argparse.ArgumentParser:
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check-sources", action="store_true",
                        help="check the supplied texts without a build; reads only")
    parser.add_argument("--build-dir", type=Path, help="PyInstaller work folder, such as build/BUS-Core")
    parser.add_argument("--out", type=Path, help="new or empty folder for the notices")
    parser.add_argument("--mode", choices=("release", "unsigned"))
    parser.add_argument("--root", type=Path, default=root)
    parser.add_argument("--sources", type=Path, default=root / "scripts" / "windows_notice_sources.json")
    parser.add_argument("--lock", type=Path, default=root / "requirements-windows.lock.txt")
    parser.add_argument("--site-packages", type=Path, action="append")
    parser.add_argument("--python-base", type=Path, default=Path(sys.base_prefix))
    parser.add_argument("--python-version", default=platform.python_version())
    return parser


def _check(args: argparse.Namespace) -> int:
    try:
        problems, unconfirmed = check_sources(
            sources_path=args.sources, lock_path=args.lock, python_version=args.python_version,
            upx_available=shutil.which("upx") is not None,
            python_base=args.python_base if sys.platform == "win32" else None,
        )
    except NoticeError as exc:
        print(f"[FAIL] {exc}")
        return 2
    for item in unconfirmed:
        print(f"[NOTICES] unconfirmed: {item['component']}: {item['detail']}")
    for problem in problems:
        print(f"[NOTICES] {problem['component']}: {problem['kind']}: {problem['detail']}")
    if problems:
        print(f"[FAIL] {len(problems)} notice input(s) would stop a signed bundle. "
              "Fix scripts/windows_notice_sources.json or the texts it names.")
        return 1
    print("[NOTICES] Supplied inputs are present and match. Only a finished build shows what ships.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    if args.check_sources:
        return _check(args)
    if not (args.build_dir and args.out and args.mode):
        parser.error("--build-dir, --out and --mode are required unless --check-sources is given")
    site_dirs = args.site_packages or sorted({Path(sysconfig.get_paths()[key]) for key in ("purelib", "platlib")})
    try:
        manifest, files = collect(
            build_dir=args.build_dir, root=args.root, sources_path=args.sources, lock_path=args.lock,
            site_dirs=site_dirs, python_base=args.python_base, python_version=args.python_version,
            upx_available=shutil.which("upx") is not None,
        )
        for problem in manifest["problems"]:
            print(f"[NOTICES] {problem['component']}: {problem['kind']}: {problem['detail']}")
        for name in manifest["not_in_build_lock"]:
            print(f"[NOTICES] shipped but not in the build lock: {name}")
        if manifest["problems"] and args.mode == "release":
            print(f"[FAIL] Third-party notices are incomplete: {len(manifest['problems'])} problem(s). "
                  "Nothing was written.")
            return 1
        write(args.out, manifest, files)
    except (NoticeError, OSError) as exc:
        print(f"[FAIL] {exc}")
        return 1
    state = "required inputs present" if manifest["complete"] else "INCOMPLETE, unsigned build only"
    if manifest["unconfirmed"]:
        state += f"; {len(manifest['unconfirmed'])} unconfirmed item(s), listed in {INDEX_NAME}"
    print(f"[NOTICES] {len(manifest['components'])} components, {len(files)} files ({state}).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
