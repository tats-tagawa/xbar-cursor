"""Thin client for Cursor's undocumented dashboard Connect RPC."""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any

API_BASE = "https://api2.cursor.sh"
SERVICE = "aiserver.v1.DashboardService"
TIMEOUT_SECONDS = 20


class CursorAPIError(Exception):
    def __init__(self, message: str, *, status: int | None = None, auth: bool = False) -> None:
        super().__init__(message)
        self.status = status
        self.auth = auth


class CursorClient:
    def __init__(
        self,
        token: str,
        api_base: str = API_BASE,
        *,
        client_type: str = "ide",
    ) -> None:
        self.token = token
        self.api_base = api_base.rstrip("/")
        self.client_type = client_type

    def call(self, method: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        body = json.dumps(payload or {}).encode("utf-8")
        request = urllib.request.Request(
            f"{self.api_base}/{SERVICE}/{method}",
            data=body,
            method="POST",
            headers={
                "Authorization": f"Bearer {self.token}",
                "Content-Type": "application/json",
                "Connect-Protocol-Version": "1",
                "x-cursor-client-type": self.client_type,
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
                raw = response.read().decode("utf-8")
        except urllib.error.HTTPError as exc:
            if exc.code in (401, 403):
                raise CursorAPIError(
                    "Session expired — sign in to Cursor again.",
                    status=exc.code,
                    auth=True,
                ) from exc
            raise CursorAPIError(
                f"Cursor API returned HTTP {exc.code}.",
                status=exc.code,
            ) from exc
        except urllib.error.URLError as exc:
            raise CursorAPIError(f"Could not reach Cursor API: {exc.reason}") from exc

        try:
            parsed = json.loads(raw) if raw else {}
        except json.JSONDecodeError as exc:
            raise CursorAPIError("Cursor API returned invalid JSON.") from exc
        if not isinstance(parsed, dict):
            raise CursorAPIError("Cursor API returned unexpected payload.")
        return parsed

    def current_period_usage(self) -> dict[str, Any]:
        return self.call("GetCurrentPeriodUsage", {})

    def plan_info(self) -> dict[str, Any]:
        return self.call("GetPlanInfo", {})

    def aggregated_usage(self, start_ms: int, end_ms: int) -> list[dict[str, Any]]:
        payload = {
            "teamId": 0,
            "userId": 0,
            "startDate": str(start_ms),
            "endDate": str(end_ms),
        }
        data = self.call("GetAggregatedUsageEvents", payload)
        rows = data.get("aggregations")
        if not isinstance(rows, list):
            return []
        return [row for row in rows if isinstance(row, dict)]
