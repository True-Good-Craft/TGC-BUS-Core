# Third-Party Software Licenses

TGC BUS Core incorporates or links against the open-source runtime and packaging components listed below. Each third-party project remains under its own license and copyright notices. Exact pinned versions and SHA-256 distribution hashes are governed by `requirements-linux.lock.txt` and `requirements-windows.lock.txt`.

---

## Core Runtime Environments

| Component | License | Upstream |
| :--- | :--- | :--- |
| **Python** | Python Software Foundation License v2 (`PSF-2.0`) | https://www.python.org |
| **SQLite** | Public Domain | https://sqlite.org |

---

## Locked Runtime Dependencies

| Package | License | Upstream |
| :--- | :--- | :--- |
| **aiofiles** | `Apache-2.0` | https://github.com/Tinche/aiofiles |
| **annotated-doc** | `MIT` | https://github.com/fastapi/annotated-doc |
| **annotated-types** | `MIT` | https://github.com/annotated-types/annotated-types |
| **anyio** | `MIT` | https://github.com/agronholm/anyio |
| **certifi** | `MPL-2.0` | https://github.com/certifi/python-certifi |
| **cffi** | `MIT` | https://github.com/python-cffi/cffi |
| **charset-normalizer** | `MIT` | https://github.com/jawah/charset_normalizer |
| **click** | `BSD-3-Clause` | https://github.com/pallets/click |
| **colorama** *(Windows)* | `BSD-3-Clause` | https://github.com/tartley/colorama |
| **cryptography** | `Apache-2.0 OR BSD-3-Clause` | https://github.com/pyca/cryptography |
| **fastapi** | `MIT` | https://github.com/fastapi/fastapi |
| **greenlet** | `MIT` | https://github.com/python-greenlet/greenlet |
| **h11** | `MIT` | https://github.com/python-hyper/h11 |
| **httpcore** | `BSD-3-Clause` | https://github.com/encode/httpcore |
| **httpx** | `BSD-3-Clause` | https://github.com/encode/httpx |
| **idna** | `BSD-3-Clause` | https://github.com/kjd/idna |
| **Jinja2** | `BSD-3-Clause` | https://github.com/pallets/jinja |
| **MarkupSafe** | `BSD-3-Clause` | https://github.com/pallets/markupsafe |
| **platformdirs** | `MIT` | https://github.com/tox-dev/platformdirs |
| **pycparser** | `BSD-3-Clause` | https://github.com/eliben/pycparser |
| **pydantic** | `MIT` | https://github.com/pydantic/pydantic |
| **pydantic-core** | `MIT` | https://github.com/pydantic/pydantic-core |
| **pydantic-settings** | `MIT` | https://github.com/pydantic/pydantic-settings |
| **python-dotenv** | `BSD-3-Clause` | https://github.com/theskumar/python-dotenv |
| **python-multipart** | `Apache-2.0` | https://github.com/Kludex/python-multipart |
| **pywin32** *(Windows)* | `PSF-2.0` | https://github.com/mhammond/pywin32 |
| **requests** | `Apache-2.0` | https://github.com/psf/requests |
| **SQLAlchemy** | `MIT` | https://github.com/sqlalchemy/sqlalchemy |
| **starlette** | `BSD-3-Clause` | https://github.com/encode/starlette |
| **typing-extensions** | `PSF-2.0` | https://github.com/python/typing_extensions |
| **typing-inspection** | `MIT` | https://github.com/pydantic/typing-inspection |
| **urllib3** | `MIT` | https://github.com/urllib3/urllib3 |
| **uvicorn** | `BSD-3-Clause` | https://github.com/encode/uvicorn |

---

## Windows Packaging & Build Toolchain (`requirements-windows.lock.txt`)

| Package | License | Upstream |
| :--- | :--- | :--- |
| **PyInstaller** | `GPL-2.0-or-later WITH Bootloader-exception` | https://github.com/pyinstaller/pyinstaller |
| **pyinstaller-hooks-contrib** | `Apache-2.0 OR GPL-2.0-or-later` | https://github.com/pyinstaller/pyinstaller-hooks-contrib |
| **altgraph** | `MIT` | https://github.com/ronaldoussoren/altgraph |
| **packaging** | `Apache-2.0 OR BSD-2-Clause` | https://github.com/pypa/packaging |
| **pefile** | `MIT` | https://github.com/erocarrera/pefile |
| **pywin32-ctypes** | `BSD-3-Clause` | https://github.com/enthought/pywin32-ctypes |
| **setuptools** | `MIT` | https://github.com/pypa/setuptools |
| **wheel** | `MIT` | https://github.com/pypa/wheel |

> **PyInstaller Bootloader Note:** The Windows onefile executable uses the PyInstaller bootloader under the PyInstaller Bootloader Exception, which explicitly permits bundling and distributing applications under compatible or distinct licenses, including `AGPL-3.0-or-later`.

---

## Test & Fuzz Tooling (Not Bundled in Release Artifacts)

Development and CI verification lockfiles (`requirements-test-*.lock.txt`, `requirements-fuzz-linux.lock.txt`) additionally use `pytest` (`MIT`), `hypothesis` (`MPL-2.0`), `sortedcontainers` (`Apache-2.0`), `attrs` (`MIT`), `iniconfig` (`MIT`), `pluggy` (`MIT`), and `atheris` (`Apache-2.0`). These packages are not shipped inside the Windows executable or production container image.
