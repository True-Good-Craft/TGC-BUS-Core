# Copyright (C) 2025-2026 True Good Craft
# SPDX-License-Identifier: AGPL-3.0-or-later
from __future__ import annotations

import re
import tomllib
from pathlib import Path

import pytest
from packaging.requirements import Requirement
from packaging.utils import canonicalize_name

pytestmark = pytest.mark.unit


REPO_ROOT = Path(__file__).resolve().parents[1]
LINUX = {"os_name": "posix", "sys_platform": "linux", "platform_system": "Linux", "python_version": "3.12"}
WINDOWS = {"os_name": "nt", "sys_platform": "win32", "platform_system": "Windows", "python_version": "3.11"}

# Required names are listed here so that dropping one from both an input and its lock still fails.
RUNTIME = frozenset({
    "aiofiles", "cryptography", "fastapi", "httpx", "jinja2", "platformdirs", "pydantic",
    "pydantic-settings", "python-multipart", "requests", "sqlalchemy", "urllib3", "uvicorn",
})
BUILD_TOOLS = frozenset({"pyinstaller", "pyinstaller-hooks-contrib", "setuptools", "wheel"})
TEST_TOOLS = frozenset({"hypothesis", "pytest"})
FUZZ_TOOLS = frozenset({"atheris"})

# lock: (input, target, required direct names, exactly pinned names, required transitive names, forbidden names)
LOCKS = {
    "requirements-linux.lock.txt": (
        "requirements.txt", LINUX, RUNTIME, frozenset(), frozenset(), {"pyinstaller", "pywin32"}),
    "requirements-windows.lock.txt": (
        "requirements-build.txt", WINDOWS, RUNTIME | BUILD_TOOLS | {"pywin32"}, BUILD_TOOLS, frozenset(), set()),
    "requirements-test-linux.lock.txt": (
        "requirements-test.txt", LINUX, TEST_TOOLS, TEST_TOOLS, frozenset(), {"colorama"}),
    "requirements-test-windows.lock.txt": (
        "requirements-test.txt", WINDOWS, TEST_TOOLS, TEST_TOOLS, {"colorama"}, set()),
    "requirements-fuzz-linux.lock.txt": (
        "requirements-fuzz.txt", LINUX, FUZZ_TOOLS, FUZZ_TOOLS, frozenset(), set()),
}


def _input_requirements(name: str) -> list[Requirement]:
    requirements: list[Requirement] = []
    for raw_line in (REPO_ROOT / name).read_text(encoding="utf-8").splitlines():
        line = raw_line.split(" #")[0].strip()
        if line.startswith("-r "):
            requirements += _input_requirements(line.removeprefix("-r ").strip())
        elif line and not line.startswith("#"):
            requirements.append(Requirement(line))
    return requirements


def _logical_requirements(text: str, name: str) -> list[str]:
    requirements: list[str] = []
    current: list[str] = []
    for raw_line in text.splitlines():
        stripped = raw_line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if raw_line[:1].isspace():
            assert current, f"orphaned continuation in {name}: {raw_line}"
            current.append(stripped.removesuffix("\\").strip())
            continue
        if current:
            requirements.append(" ".join(current))
        current = [stripped.removesuffix("\\").strip()]
    if current:
        requirements.append(" ".join(current))
    return requirements


def _locked_versions(text: str, name: str, target: dict[str, str]) -> dict[str, str]:
    exact_pin = re.compile(r"^[A-Za-z0-9_.-]+==[^ ;]+(?:\s*;.*)?$")
    requirements = _logical_requirements(text, name)
    assert requirements, f"empty dependency lock: {name}"
    versions: dict[str, str] = {}
    for requirement in requirements:
        declaration, *hashes = requirement.split(" --hash=sha256:")
        assert exact_pin.fullmatch(declaration), f"non-exact dependency in {name}: {declaration}"
        assert hashes, f"missing SHA-256 hash in {name}: {declaration}"
        assert all(re.fullmatch(r"[0-9a-f]{64}", digest) for digest in hashes)
        entry = Requirement(declaration)
        assert entry.marker is None or entry.marker.evaluate(target), f"off-target entry in {name}: {declaration}"
        package = canonicalize_name(entry.name)
        assert package not in versions, f"duplicate package in {name}: {package}"
        versions[package] = next(iter(entry.specifier)).version
    return versions


def _assert_lock_matches(
    name: str,
    lock_text: str,
    inputs: list[Requirement],
    target: dict[str, str],
    required: frozenset[str],
    exact: frozenset[str],
    transitive: frozenset[str] | set[str] = frozenset(),
    forbidden: frozenset[str] | set[str] = frozenset(),
) -> None:
    locked = _locked_versions(lock_text, name, target)
    applicable = [item for item in inputs if item.marker is None or item.marker.evaluate(target)]
    declared = {canonicalize_name(item.name) for item in applicable}

    assert not required - declared, f"required package missing from input of {name}: {required - declared}"
    needed = declared | required | transitive
    assert not needed - locked.keys(), f"package missing from {name}: {needed - locked.keys()}"
    assert not forbidden & locked.keys(), f"forbidden package in {name}: {forbidden & locked.keys()}"
    for item in applicable:
        package = canonicalize_name(item.name)
        version = locked[package]
        assert item.specifier.contains(version, prereleases=True), (
            f"{name} violates input constraint {item}: locked {version}"
        )
        if package in exact:
            pins = [(spec.operator, spec.version) for spec in item.specifier]
            assert pins == [("==", version)], f"exact pin required for {name}: {item}, locked {version}"


@pytest.mark.parametrize("lock_name", LOCKS)
def test_dependency_locks_are_exact_hashed_and_match_inputs(lock_name: str) -> None:
    input_name, *contract = LOCKS[lock_name]
    lock_text = (REPO_ROOT / lock_name).read_text(encoding="utf-8")

    _assert_lock_matches(lock_name, lock_text, _input_requirements(input_name), *contract)


@pytest.mark.parametrize(
    ("inputs", "lock", "failure"),
    [
        pytest.param(("lib>=2,<3",), ("lib==2.5 H",), "required package missing from input", id="removed-both-sides"),
        pytest.param(("tool>=1.0", "lib>=2,<3"), ("tool==1.0 H", "lib==2.5 H"), "exact pin required", id="weakened-pin"),
        pytest.param(("tool==1.0", "lib>=2,<3"), ("tool==1.0 H", "lib==3.0 H"), "violates input", id="broken-bound"),
        pytest.param(("tool==1.0", "lib>=2,<3"), ("tool==1.0", "lib==2.5 H"), "missing SHA-256 hash", id="lost-hash"),
    ],
)
def test_lock_contract_rejects_regressions(inputs: tuple[str, ...], lock: tuple[str, ...], failure: str) -> None:
    def check(input_lines: tuple[str, ...], lock_lines: tuple[str, ...]) -> None:
        text = "\n".join(lock_lines).replace(" H", " --hash=sha256:" + "0" * 64)
        _assert_lock_matches(
            "fixture", text, [Requirement(line) for line in input_lines], LINUX,
            required=frozenset({"tool", "lib"}), exact=frozenset({"tool"}),
        )

    check(("tool==1.0", "lib>=2,<3"), ("tool==1.0 H", "lib==2.5 H"))
    with pytest.raises(AssertionError, match=failure):
        check(inputs, lock)


def test_build_backend_pins_match_release_build_input() -> None:
    project = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    backend = [Requirement(line) for line in project["build-system"]["requires"]]

    assert {item.name for item in backend} == {"setuptools", "wheel"}
    assert {str(item) for item in backend} <= {str(item) for item in _input_requirements("requirements-build.txt")}


def test_ci_locked_install_stops_on_first_failure_on_both_platforms() -> None:
    workflow = (REPO_ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    step = workflow.split("      - name: Install locked runtime and test tooling\n", 1)[1].split(
        "\n      - name:", 1
    )[0]
    assert "        shell: bash\n" in step
    assert "continue-on-error" not in step
    commands = step.split("        run: |\n", 1)[1].strip().splitlines()
    assert commands[0] == "set -e"
    assert [line.strip() for line in commands[-3:]] == [
        'python -m pip install --require-hashes -r "${{ matrix.lockfile }}"',
        'python -m pip install --require-hashes -r "${{ matrix.test-lockfile }}"',
        "python -m pip check",
    ]


def test_ci_uses_matching_hash_locked_test_graphs() -> None:
    workflow = (REPO_ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    security_workflow = (REPO_ROOT / ".github" / "workflows" / "security-audit.yml").read_text(
        encoding="utf-8"
    )

    assert "test-lockfile: requirements-test-linux.lock.txt" in workflow
    assert "test-lockfile: requirements-test-windows.lock.txt" in workflow
    assert 'pip install --require-hashes -r "${{ matrix.test-lockfile }}"' in workflow
    joined = workflow.replace("\\\n", " ")
    assert not re.search(r"\bpip3?\s+install\b[^\n&|]*(?<![\w./-])pytest(?![\w./-])", joined, re.IGNORECASE)
    assert "test-lockfile: requirements-test-linux.lock.txt" in security_workflow
    assert "test-lockfile: requirements-test-windows.lock.txt" in security_workflow
    assert 'python -m pip_audit\n          --require-hashes\n          -r "${{ matrix.test-lockfile }}"' in security_workflow


def test_linux_fuzz_graph_is_locked_audited_and_bounded() -> None:
    workflow = (REPO_ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    security_workflow = (REPO_ROOT / ".github" / "workflows" / "security-audit.yml").read_text(
        encoding="utf-8"
    )

    assert "fuzz-lockfile: requirements-fuzz-linux.lock.txt" in workflow
    assert 'pip install --only-binary=:all: --require-hashes -r "${{ matrix.fuzz-lockfile }}"' in workflow
    assert "python fuzz/fuzz_manifest.py -atheris_runs=512 -max_len=65537 -timeout=5 -rss_limit_mb=1024 -seed=1" in workflow
    assert "python fuzz/fuzz_paths_zip.py -atheris_runs=512 -max_len=1027 -timeout=5 -rss_limit_mb=1024 -seed=1" in workflow
    assert "fuzz-lockfile: requirements-fuzz-linux.lock.txt" in security_workflow
    assert 'python -m pip_audit\n          --require-hashes\n          -r "${{ matrix.fuzz-lockfile }}"' in security_workflow


def test_container_uses_digest_pinned_image_and_linux_lock() -> None:
    dockerfile = (REPO_ROOT / "Dockerfile").read_text(encoding="utf-8")

    assert re.search(r"^FROM python:3\.12-slim@sha256:[0-9a-f]{64}$", dockerfile, re.MULTILINE)
    assert "COPY requirements-linux.lock.txt ." in dockerfile
    assert "--only-binary=:all:" in dockerfile
    assert "--require-hashes" in dockerfile
    assert "-r requirements-linux.lock.txt" in dockerfile
    assert "apt-get" not in dockerfile
    assert "urllib.request.urlopen" in dockerfile
