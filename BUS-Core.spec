# -*- mode: python ; coding: utf-8 -*-

import os
from pathlib import Path

ROOT = Path(SPECPATH).resolve()

# scripts/build_core.ps1 names its generated copy here. A direct spec build uses
# the tracked mirror. A named file that does not exist is an error, not a fallback.
_named_version_file = os.environ.get('BUSCORE_VERSION_FILE')
if _named_version_file is None:
    VERSION_FILE = ROOT / 'scripts' / '_win_version_info.txt'
else:
    VERSION_FILE = Path(_named_version_file)
    if not VERSION_FILE.is_file():
        raise FileNotFoundError(f'BUSCORE_VERSION_FILE does not name a file: {_named_version_file!r}')

a = Analysis(
    [str(ROOT / 'launcher.py')],
    pathex=[str(ROOT)],
    binaries=[],
    datas=[
        (str(ROOT / 'core' / 'ui'), 'core/ui'),
        (str(ROOT / 'license'), 'license'),
        (str(ROOT / 'SOT.md'), 'license'),
    ],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "PIL", "pystray",  # Reused build environments may retain retired packages.
        # Test tooling shares the release build environment. Only optional imports reach it.
        "pytest", "_pytest", "pygments",
    ],
    noarchive=False,
    optimize=0,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='BUS-Core',
    # Canonical Windows release format: a self-contained onefile executable.
    # Keep these explicit so a future PyInstaller default cannot change the contract.
    exclude_binaries=False,
    append_pkg=True,
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(ROOT / 'core' / 'ui' / 'Logo.ico'),
    version=str(VERSION_FILE),
)
