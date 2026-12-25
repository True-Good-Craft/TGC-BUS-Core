# Copyright (C) 2025-2026 True Good Craft
# SPDX-License-Identifier: AGPL-3.0-or-later

from __future__ import annotations

import os
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings
from platformdirs import PlatformDirs


_platform_dirs = PlatformDirs(appname="buscore", appauthor="tgc", ensure_exists=False)


def _resolve_buscore_home() -> Path:
    configured_home = os.environ.get("BUSCORE_HOME")
    if configured_home:
        return Path(configured_home).expanduser().resolve()
    return Path(_platform_dirs.user_data_dir)


BUSCORE_HOME: Path = _resolve_buscore_home()
DATA_DIR: Path = BUSCORE_HOME / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)


class Settings(BaseSettings):
    host: str = "127.0.0.1"
    port: int = 8765
    buscore_home: str | None = Field(default=None, alias="BUSCORE_HOME")
    session_cookie_name: str = "bus_session"
    same_site: str = "lax"
    secure_cookie: bool = False

    # Version-agnostic config for pydantic-settings 2.x
    model_config = {
        "env_prefix": "BUSCORE_",
        "env_file": ".env",
        "extra": "ignore",
        "populate_by_name": True,
    }

    def dirs(self) -> PlatformDirs:
        return PlatformDirs(appname="buscore", appauthor="tgc", ensure_exists=True)

    def resolve_data_dir(self) -> Path:
        base = Path(self.buscore_home) if self.buscore_home else Path(self.dirs().user_data_path)
        base.mkdir(parents=True, exist_ok=True)
        return base
