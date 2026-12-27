# Copyright (C) 2025-2026 True Good Craft
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Run-scoped ASGI adapter only for the disposable smoke helper."""
import os
from pathlib import Path
from uuid import UUID


def scoped_app(app, run, proof):
    prefix = f"/_smoke/{run}"

    async def wrapped(scope, receive, send):
        if scope["type"] == "lifespan":
            return await app(scope, receive, send)
        if scope["type"] != "http":
            return await send({"type": "websocket.close"})
        if not scope["path"].startswith(prefix + "/"):
            await send({"type": "http.response.start", "status": 404, "headers": []})
            return await send({"type": "http.response.body", "body": b""})
        child = dict(scope, path=scope["path"][len(prefix):])
        if "raw_path" in scope:
            child["raw_path"] = scope["raw_path"][len(prefix):]

        async def reply(message):
            if child["path"] == "/health" and message["type"] == "http.response.start":
                headers = list(message.get("headers", []))
                headers.append((b"x-smoke-run", proof.encode("ascii")))
                message = dict(message, headers=headers)
            await send(message)

        return await app(child, receive, reply)

    return wrapped


def create_app():
    run = str(UUID(os.environ["BUS_SMOKE_RUN"]))
    proof = UUID(os.environ["BUS_SMOKE_PROOF"]).hex
    root = Path(os.environ["LOCALAPPDATA"]).resolve()
    if (root.name != f"buscore-smoke-{run}"
            or Path(os.environ["BUS_DB"]).resolve() != root / "app.db"
            or Path(os.environ["BUSCORE_HOME"]).resolve() != root / "BUSCore"):
        raise RuntimeError("Expected disposable smoke paths")
    from core.api.http import create_app as factory

    return scoped_app(factory(), run, proof)
