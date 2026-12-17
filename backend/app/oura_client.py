"""Minimal client for the Oura API v2 (https://cloud.ouraring.com/v2/docs)."""

import time
from datetime import date
from typing import Any

import httpx

API_BASE = "https://api.ouraring.com/v2/usercollection"

# The API requires every request to identify the application.
USER_AGENT = "OuraAssistant/0.2 (+https://github.com/saeid00065/oura-assistant)"

# Collections synced into the local database.
COLLECTIONS = [
    "daily_sleep",
    "daily_readiness",
    "daily_activity",
    "sleep",
    "daily_stress",
    "daily_spo2",
    "daily_resilience",
    "daily_cardiovascular_age",
    "vO2_max",
    "workout",
]


class OuraAuthError(Exception):
    """The token is missing, expired or lacks the required scopes."""


class OuraClient:
    def __init__(self, token: str):
        self._client = httpx.Client(
            base_url=API_BASE,
            headers={"Authorization": f"Bearer {token}", "User-Agent": USER_AGENT},
            timeout=30,
        )

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> "OuraClient":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def _get(self, path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        for attempt in range(4):
            resp = self._client.get(path, params=params)
            if resp.status_code == 429:
                time.sleep(min(int(resp.headers.get("Retry-After", 2 ** attempt)), 60))
                continue
            if resp.status_code == 401:
                raise OuraAuthError("Oura rejected the access token (expired or revoked). Please sign in again.")
            if resp.status_code == 403:
                raise OuraAuthError(
                    f"Oura denied access to {path}: the scope was not granted or the Oura membership has expired.")
            resp.raise_for_status()
            return resp.json()
        raise RuntimeError("Oura API rate limit: too many retries")

    def personal_info(self) -> dict[str, Any]:
        return self._get("/personal_info")

    def fetch(self, collection: str, start: date, end: date) -> list[dict[str, Any]]:
        """Fetch every document in a collection between two days, following pagination."""
        params: dict[str, Any] = {"start_date": start.isoformat(), "end_date": end.isoformat()}
        items: list[dict[str, Any]] = []
        while True:
            payload = self._get(f"/{collection}", params)
            items.extend(payload.get("data", []))
            next_token = payload.get("next_token")
            if not next_token:
                return items
            params = {**params, "next_token": next_token}
