# Copyright (C) 2025-2026 True Good Craft
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Strict, optional BUS Core product telemetry."""

from .client import (
    ALLOWED_EVENT_NAMES,
    TelemetryClient,
    clear_telemetry_queue,
    emit_startup_telemetry,
    emit_telemetry,
    flush_telemetry,
    start_telemetry_flush,
    telemetry_status,
)

__all__ = [
    "ALLOWED_EVENT_NAMES",
    "TelemetryClient",
    "clear_telemetry_queue",
    "emit_startup_telemetry",
    "emit_telemetry",
    "flush_telemetry",
    "start_telemetry_flush",
    "telemetry_status",
]
