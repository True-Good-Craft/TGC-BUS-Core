# Contributing to TGC BUS Core

Thank you for helping improve TGC BUS Core.

## Project License

TGC BUS Core is free and open-source software licensed under the **GNU Affero General Public License v3.0 or later (`AGPL-3.0-or-later`)**.

By submitting a contribution (code, tests, or documentation), you confirm that:

1. You authored the contribution or otherwise hold the legal right to submit it, and
2. You agree that your contribution may be distributed under `AGPL-3.0-or-later`.

Separate commit `Signed-off-by:` DCO lines are not required.

## Governance & Engineering Workflow

Repository work is governed by the checked-in engineering documents at the repository root:

1. Read `AGENTS.md` before inspecting runtime state or modifying files.
2. Read `SOT.md` and the current `CHANGELOG.md` entry before changing behavior or contracts.
3. Read `OPERATIONS.md` before analytics, update-check, or runtime diagnosis.
4. Keep changes minimal, behavior-preserving unless explicitly approved, and accompanied by focused regression tests, `CHANGELOG.md` updates, and an `INTERNAL_VERSION` bump in `core/version.py`.

See the root [`CONTRIBUTING.md`](../CONTRIBUTING.md) in the source repository for full validation and change-control gates.
