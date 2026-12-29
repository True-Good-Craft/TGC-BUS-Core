# SPDX-License-Identifier: AGPL-3.0-or-later
# TGC BUS Core (Business Utility System Core)
# Copyright (C) 2025 True Good Craft
#
# This file is part of TGC BUS Core.
#
# TGC BUS Core is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as
# published by the Free Software Foundation, either version 3 of the
# License, or (at your option) any later version.
#
# TGC BUS Core is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU Affero General Public License for more details.
#
# You should have received a copy of the GNU Affero General Public License
# along with TGC BUS Core.  If not, see <https://www.gnu.org/licenses/>.

from __future__ import annotations

import hashlib
import json
import logging
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

from core.services.capabilities import registry
from core.services.capabilities.registry import MANIFEST_PATH
from core.domain.bootstrap import get_broker, set_broker
from core.contracts.plugin_v2 import PluginV2
from core.runtime.crypto import decrypt, encrypt
from core.runtime.journal import JournalManager
from core.runtime.policy import PolicyEngine
from core.runtime.sandbox import SandboxError, run_transform
from core.version import VERSION
from tgc.bootstrap_fs import DATA, LOGS, ensure_first_run


@dataclass
class PluginRecord:
    id: str
    name: str
    version: str
    services: List[str]
    scopes: List[str]
    manifest: Dict[str, Any]
    configured: bool
    instance: PluginV2 = field(repr=False)


class CoreAlpha:
    def __init__(self, *, policy_path: Path) -> None:
        self.run_id = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
        self.bootstrap = ensure_first_run()
        self.policy = PolicyEngine(policy_path)
        self.journal = JournalManager(DATA)
        set_broker()
        self.broker = get_broker()
        self.ready = True
        self._lock = threading.Lock()
        # Always empty since plugin discovery was retired; transform and the
        # transparency report still read it.
        self._plugins: List[PluginRecord] = []
        self.session_token: Optional[str] = None
        self._register_core_capabilities()

    def _register_core_capabilities(self) -> None:
        try:
            local_status = self.broker.service_call("local_fs", "status", {}) or {}
        except Exception:
            local_status = {}
        local_configured = bool(local_status.get("configured"))
        roots = local_status.get("roots") if isinstance(local_status.get("roots"), list) else []
        registry.upsert(
            "local.files.read",
            provider="core",
            status="ready" if local_configured else "blocked",
            policy={
                "allowed": local_configured,
                "reason": None if local_configured else "no_roots",
            },
            meta={"configured": local_configured, "roots_count": len(roots or [])},
        )
        registry.emit_manifest_async()

    def configure_session_token(self, token: str) -> None:
        self.session_token = token

    # ---- primitives ----
    def read(self, source: str, selector: Dict[str, Any], limits: Optional[Dict[str, Any]]) -> Dict[str, Any]:
        decision = self.policy.evaluate("read", {"source": source, **(selector or {})})
        return {
            "source": source,
            "selector": selector or {},
            "limits": limits or {},
            "allowed": decision.allowed,
            "reasons": list(decision.reasons),
        }

    def transform(
        self,
        *,
        plugin_id: str,
        fn: str,
        input_payload: Dict[str, Any],
        limits: Optional[Dict[str, Any]],
        idempotency_key: str,
    ) -> Dict[str, Any]:
        metadata = {"plugin": plugin_id, "fn": fn}
        policy_decision = self.policy.evaluate("transform", metadata)
        if not policy_decision.allowed:
            return {"proposal": None, "policy": policy_decision}
        payload = {"input": input_payload, "limits": limits or {}}
        try:
            result = run_transform(plugin_id, fn, payload)
        except SandboxError as exc:
            return {"proposal": {"error": str(exc)}, "policy": policy_decision}
        proposal = result.get("proposal") or {}
        inputs_hash = hashlib.sha256(json.dumps(input_payload, sort_keys=True).encode("utf-8")).hexdigest()
        proposal_hash = hashlib.sha256(json.dumps(proposal, sort_keys=True).encode("utf-8")).hexdigest()
        try:
            self.journal.prepare(
                run_id=self.run_id,
                actor=plugin_id,
                intent="transform",
                idempotency_key=idempotency_key,
                inputs_hash=inputs_hash,
                proposal_hash=proposal_hash,
                policy_version=self.policy.version,
            )
        except ValueError as exc:
            return {"proposal": {"error": str(exc)}, "policy": policy_decision}
        for record in self._plugins:
            if record.id == plugin_id:
                for cap in record.manifest.get("provides", []):
                    registry.upsert(
                        cap,
                        provider=plugin_id,
                        status="ready",
                        policy={"allowed": True},
                    )
        registry.emit_manifest_async()
        return {"proposal": proposal, "policy": policy_decision}

    def write(self, target: str, proposal: Dict[str, Any], idempotency_key: str) -> Dict[str, Any]:
        metadata = {"target": target}
        decision = self.policy.evaluate("write", metadata)
        if not decision.allowed:
            return {"status": "denied", "policy": decision}
        inputs_hash = hashlib.sha256(json.dumps({"target": target}, sort_keys=True).encode("utf-8")).hexdigest()
        proposal_hash = hashlib.sha256(json.dumps(proposal, sort_keys=True).encode("utf-8")).hexdigest()
        try:
            journal_entry = self.journal.prepare(
                run_id=self.run_id,
                actor="core",
                intent="write",
                idempotency_key=idempotency_key,
                inputs_hash=inputs_hash,
                proposal_hash=proposal_hash,
                policy_version=self.policy.version,
            )
        except ValueError as exc:
            return {"status": "error", "policy": decision, "error": str(exc)}
        self.journal.commit(journal_entry["journal_id"], result="commit")
        return {"status": "committed", "policy": decision, "journal_id": journal_entry["journal_id"]}

    def encrypt(self, dek_id: str, chunks: List[Any]) -> List[str]:
        return encrypt(dek_id, chunks)

    def decrypt(self, dek_id: str, chunks: List[str]) -> List[str]:
        return decrypt(dek_id, chunks)

    # ---- transparency ----
    @staticmethod
    def _telemetry_consent_label() -> str:
        """Report effective consent (not delivery): on, off or unavailable."""
        try:
            from core.telemetry import telemetry_status

            status = telemetry_status()
            if status.get("last_error_category") == "status_unavailable":
                return "unavailable"
            return "on" if status["enabled"] else "off"
        except Exception:
            return "unavailable"

    def transparency_report(self) -> Dict[str, Any]:
        enabled = [p.id for p in self._plugins if p.configured]
        caps = [
            {
                "cap": cap.cap,
                "provider": cap.provider,
                "status": cap.status,
                "policy": cap.policy,
            }
            for cap in registry.list()
        ]
        return {
            "version": VERSION,
            "policy_mode": self.policy.mode,
            "telemetry": self._telemetry_consent_label(),
            "enabled_plugins": enabled,
            "capability_summary": caps,
            "journal_path": str(self.journal.journal_path),
            "audit_path": str(self.journal.audit_path),
            "manifest_path": str(MANIFEST_PATH),
            "data_paths": [str(DATA), str(LOGS)],
            "retention_policy": {"journal": "manual", "logs": "manual"},
        }


__all__ = ["CoreAlpha", "PluginRecord"]
