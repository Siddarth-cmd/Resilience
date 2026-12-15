import asyncio
import json
import math
import os
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit

import httpx

from .models import (
    Metric,
    Observation,
    now,
)


class Sources:
    def __init__(self, store):
        self.store = store
        self.last = {}

    async def http(self, base, path, token=None, ca=None, params=None, auth=None):
        import ssl

        url = urlsplit(base)
        if url.scheme not in {"http", "https"} or not url.hostname or url.username or url.password or url.query or url.fragment:
            raise ValueError("Invalid base URL")
        if (token or auth) and url.scheme != "https" and url.hostname not in {"localhost", "127.0.0.1", "::1"}:
            raise ValueError("TLS required")
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        verify = ssl.create_default_context(cafile=ca) if ca else True
        async with httpx.AsyncClient(timeout=3, verify=verify, trust_env=False) as client:
            res = await client.get(base.rstrip("/") + path, headers=headers, params=params, auth=auth)
            res.raise_for_status()
            return res.json()

    async def observe(self, key, integration, setting, reader):
        target = os.getenv(setting)
        if not target:
            return Observation(integration=integration, configured=False, availability="not_configured", reason=f"Set {setting} to enable this source.")
        try:
            async with asyncio.timeout(8):
                data = await reader(target)
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, httpx.HTTPError):
            return Observation(integration=integration, configured=True, availability="unavailable", last_success_at=self.last.get(key), reason="The configured source could not be read or validated.")
        self.last[key] = now()
        return Observation(integration=integration, configured=True, availability="available", last_success_at=self.last[key], reason="Observation succeeded.", data=data)

    @staticmethod
    def read_snapshot_section(path: str, section: str) -> dict:
        p = Path(path)
        with p.open("rb") as stream:
            payload = stream.read(16 * 1024 * 1024 + 1)
        if len(payload) > 16 * 1024 * 1024:
            raise ValueError("Telemetry snapshot exceeds size limit")
        doc = json.loads(payload)
        if not isinstance(doc, dict) or section not in doc:
            raise ValueError(f"Missing section {section}")
        sec = doc[section]
        if not isinstance(sec, dict) or sec.get("availability") != "available" or sec.get("data") is None:
            raise ValueError(sec.get("reason", "Section unavailable") if isinstance(sec, dict) else "Invalid section")
        return sec["data"]

    async def telemetry(self, path: str, section: str) -> dict:
        return await asyncio.to_thread(self.read_snapshot_section, path, section)

    async def prometheus(self, base):
        values = {}
        for name, expr in {
            "request_rate": "sum(rate(resilience_http_requests_total[5m]))",
            "error_rate": 'sum(rate(resilience_http_requests_total{status_class="5xx"}[5m]))',
        }.items():
            body = await self.http(base, "/api/v1/query", params={"query": expr})
            if body["status"] != "success":
                raise ValueError("Query failed")
            rows = body["data"]["result"]
            stamp, value = rows[0]["value"] if rows else (None, None)
            number = float(value) if value is not None else None
            values[name] = Metric(
                value=number if number is not None and math.isfinite(number) else None,
                unit="requests/second",
                sampled_at=datetime.fromtimestamp(stamp, UTC) if stamp is not None else None,
            )
        return values
