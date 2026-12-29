# Dependency management

BUS Core separates dependency policy from deployable dependency graphs:

- `requirements.txt` defines bounded direct runtime dependencies and minimum security floors.
- `requirements-build.txt` adds the governed Windows/PyInstaller toolchain.
- `requirements-test.txt` defines pinned test tooling, including property-based tests.
- `requirements-test-linux.lock.txt` and `requirements-test-windows.lock.txt` are the
  hash-locked test-tool graphs used by the matching CI platforms.
- `requirements-fuzz.txt` defines the Linux-only Atheris tool, and
  `requirements-fuzz-linux.lock.txt` is its hash-locked Python 3.12 graph.
- `requirements-linux.lock.txt` is the complete Python 3.12 Linux runtime graph used by Docker and Linux CI.
- `requirements-windows.lock.txt` is the complete Python 3.11 Windows runtime and release-build graph.

The lock files pin every package and include PyPI distribution hashes. Do not edit them by hand.
Their `.txt` suffix is deliberate: GitHub Dependabot's pip updater scans text requirement files. Its refreshes have
missed new transitive dependencies before, which fails a hash-checked install, so review them like any other refresh.

## Refresh the locks

`scripts/refresh_locks.py` checks, previews and applies all five locks together.

| Mode | Needs | Writes |
| --- | --- | --- |
| `check` | Offline. No uv. The `packaging` library | Nothing |
| `preview` | uv 0.11.33 and the package index | Nothing |
| `apply` | uv 0.11.33 and the package index | Changed locks only |

`preview`, `apply` and installing uv make outbound requests, so each needs explicit approval
(see [AGENTS.md](../AGENTS.md#3-scope-and-approval-gates)). The tool never installs uv and refuses any other version.

From the repository root, in an activated environment that has the locked Windows or test packages:

```powershell
python -m pip install uv==0.11.33
python scripts/refresh_locks.py check
python scripts/refresh_locks.py preview --upgrade-package urllib3
python scripts/refresh_locks.py apply --upgrade-package urllib3 --cutoff <cutoff printed by preview>
```

- Existing pins are kept unless you ask. `--upgrade-package NAME` can be repeated and applies to all five locks.
  `--upgrade` moves every pin. Confirm that the report lists the change you asked for.
- All five resolve against one UTC cutoff, by default the current time. `--cutoff` replays an earlier one. This
  narrows the difference between runs but does not guarantee that `apply` repeats `preview`: index content can change.
  Compare the two reports.
- Exit codes: `0` success, `1` `check` found problems, `2` stopped with nothing written, `3` `apply` failed while
  replacing files.
- Before the first upgrade, run `preview` with no options. It should report every lock unchanged. Investigate any
  other result before using `apply`.

`check` confirms headers, exact pins, the form of each SHA-256 hash, direct requirements against the inputs, and that
shared packages agree. It does not prove that hashes match the package index, that transitive dependencies are
complete, or that anything is up to date.

### Review and record

Review the lock diff yourself or have someone else do it: added and removed packages, moved versions and hash changes.
A new package may need an entry in [THIRD_PARTY_LICENSES.md](../license/THIRD_PARTY_LICENSES.md). Review
direct-dependency bounds before accepting a major-version update. Commit each input change and all affected locks
together. The `CHANGELOG.md` entry records the actual cutoff, the upgrade options and the package changes, and
`INTERNAL_VERSION` advances. A lock-only change needs both even though the trace guard does not check `.txt` files.

### Recovery

All five are validated before any is written. If replacing one fails, the tool restores those already replaced and
leaves alone any file edited since. It is not atomic against a crash or a killed process. After an interruption, run
`git status` and `check`. If recovery is incomplete, the tool prints the path of each original it kept beside the lock.
`git restore -- <lock files>` also discards any other uncommitted edits to those files.

## Verify a refresh

Resolving for another platform from one machine is not proof. Install natively on both platforms, in fresh virtual
environments.

On Linux/Python 3.12:

```bash
python -m pip install --require-hashes -r requirements-linux.lock.txt
python -m pip install --require-hashes -r requirements-test-linux.lock.txt
python -m pip install --only-binary=:all: --require-hashes -r requirements-fuzz-linux.lock.txt
python -m pip check
pip-audit --require-hashes -r requirements-linux.lock.txt
pip-audit --require-hashes -r requirements-test-linux.lock.txt
pip-audit --require-hashes -r requirements-fuzz-linux.lock.txt
```

On Windows/Python 3.11:

```powershell
py -3.11 -m pip install --require-hashes -r requirements-windows.lock.txt
py -3.11 -m pip install --require-hashes -r requirements-test-windows.lock.txt
py -3.11 -m pip check
py -3.11 -m pip_audit --require-hashes -r requirements-windows.lock.txt
py -3.11 -m pip_audit --require-hashes -r requirements-test-windows.lock.txt
```

Then run the full test and release-build gates. A lock refresh is not complete until both platforms resolve, audit cleanly, and pass their tests.

## Container base image

`Dockerfile` keeps the readable `python:3.12-slim` tag and pins its multi-platform manifest digest. Python packages must come from hash-verified wheels, so an unsupported platform fails closed instead of compiling an unreviewed source distribution. The health check uses Python's standard library, leaving no mutable `apt` package layer. Dependabot proposes digest updates; review the upstream Python image change and rebuild before accepting one.
