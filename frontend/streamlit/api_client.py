"""Thin HTTP client for the DistriMind FastAPI backend.

All business logic lives in the backend; this module only performs authenticated
HTTP calls, transparently refreshes expired access tokens and normalises the API
error envelope into :class:`APIError`.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from typing import Any, Iterator

import requests


DEFAULT_BASE_URL = os.getenv("DISTRIMIND_API_URL", "http://localhost:8000/api/v1")


@dataclass
class APIError(Exception):
    status_code: int
    code: str
    message: str
    details: Any = None

    def __str__(self) -> str:  # pragma: no cover - display helper
        return self.message


@dataclass
class SessionExpired(APIError):
    def __init__(self) -> None:
        super().__init__(401, "session_expired", "Your session has expired. Please sign in again.")


@dataclass
class Tokens:
    access_token: str
    refresh_token: str
    user: dict[str, Any] = field(default_factory=dict)


class APIClient:
    def __init__(self, base_url: str | None = None) -> None:
        self.base_url = (base_url or DEFAULT_BASE_URL).rstrip("/")
        self.access_token: str | None = None
        self.refresh_token: str | None = None
        self.user: dict[str, Any] | None = None
        self._session = requests.Session()

    # ------------------------------------------------------------------ tokens
    def apply_tokens(self, tokens: Tokens) -> None:
        self.access_token = tokens.access_token
        self.refresh_token = tokens.refresh_token
        if tokens.user:
            self.user = tokens.user

    def clear(self) -> None:
        self.access_token = None
        self.refresh_token = None
        self.user = None

    @property
    def authenticated(self) -> bool:
        return bool(self.access_token)

    def _headers(self) -> dict[str, str]:
        headers = {"Accept": "application/json"}
        if self.access_token:
            headers["Authorization"] = f"Bearer {self.access_token}"
        return headers

    # ----------------------------------------------------------------- request
    def request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json_body: dict[str, Any] | None = None,
        retry: bool = True,
        timeout: int = 60,
    ) -> Any:
        url = f"{self.base_url}{path}"
        response = self._session.request(
            method,
            url,
            params=params,
            json=json_body,
            headers=self._headers(),
            timeout=timeout,
        )
        if response.status_code == 401 and retry and self.refresh_token:
            self._refresh()
            return self.request(
                method, path, params=params, json_body=json_body, retry=False, timeout=timeout
            )
        if response.status_code >= 400:
            raise self._error(response)
        if response.status_code == 204 or not response.content:
            return None
        return response.json()

    def _error(self, response: requests.Response) -> APIError:
        try:
            payload = response.json()
            detail = payload.get("error", {})
            message = detail.get("message", response.text or "Request failed")
            details = detail.get("details")
            # Surface validation field details so the UI can show what failed.
            if details and isinstance(details, list):
                parts = []
                for item in details[:5]:
                    if isinstance(item, dict):
                        loc = ".".join(str(x) for x in item.get("loc", []) if x not in {"body"})
                        msg = item.get("msg") or item.get("message") or str(item)
                        parts.append(f"{loc}: {msg}" if loc else msg)
                    else:
                        parts.append(str(item))
                if parts:
                    message = f"{message} ({'; '.join(parts)})"
            elif details and isinstance(details, dict) and details.get("message"):
                message = f"{message} ({details['message']})"
            return APIError(
                status_code=response.status_code,
                code=detail.get("code", "http_error"),
                message=message,
                details=details,
            )
        except (ValueError, AttributeError):
            return APIError(response.status_code, "http_error", response.text or "Request failed")

    def _refresh(self) -> None:
        if not self.refresh_token:
            raise SessionExpired()
        response = self._session.post(
            f"{self.base_url}/auth/refresh",
            json={"refresh_token": self.refresh_token},
            headers={"Accept": "application/json"},
            timeout=30,
        )
        if response.status_code >= 400:
            self.clear()
            raise SessionExpired()
        payload = response.json()
        self.access_token = payload["access_token"]
        self.refresh_token = payload["refresh_token"]
        self.user = payload.get("user", self.user)

    # ----------------------------------------------------------------- helpers
    def get(self, path: str, **params: Any) -> Any:
        return self.request("GET", path, params=params or None)

    def post(self, path: str, body: dict[str, Any] | None = None, **params: Any) -> Any:
        return self.request("POST", path, json_body=body, params=params or None)

    def patch(self, path: str, body: dict[str, Any] | None = None) -> Any:
        return self.request("PATCH", path, json_body=body)

    def delete(self, path: str) -> Any:
        return self.request("DELETE", path)

    # ------------------------------------------------------------------- auth
    def login(self, email: str, password: str) -> Tokens:
        payload = self.request(
            "POST", "/auth/login", json_body={"email": email, "password": password}, retry=False
        )
        tokens = Tokens(payload["access_token"], payload["refresh_token"], payload.get("user", {}))
        self.apply_tokens(tokens)
        return tokens

    def signup(self, body: dict[str, Any]) -> Tokens:
        payload = self.request("POST", "/auth/signup", json_body=body, retry=False)
        tokens = Tokens(payload["access_token"], payload["refresh_token"], payload.get("user", {}))
        self.apply_tokens(tokens)
        return tokens

    def logout(self) -> None:
        if self.refresh_token:
            try:
                self.request(
                    "POST", "/auth/logout", json_body={"refresh_token": self.refresh_token}, retry=False
                )
            except APIError:
                pass
        self.clear()

    def me(self) -> dict[str, Any]:
        user = self.get("/auth/me")
        self.user = user
        return user

    # ------------------------------------------------------------------- chat
    def stream_message(
        self, conversation_id: str, body: dict[str, Any]
    ) -> Iterator[dict[str, Any]]:
        """Yield parsed SSE frames from the backend streaming endpoint."""
        response = self._session.post(
            f"{self.base_url}/conversations/{conversation_id}/stream",
            json=body,
            headers={**self._headers(), "Accept": "text/event-stream"},
            stream=True,
            timeout=300,
        )
        if response.status_code == 401 and self.refresh_token:
            response.close()
            self._refresh()
            yield from self.stream_message(conversation_id, body)
            return
        if response.status_code >= 400:
            raise self._error(response)
        event_name: str | None = None
        try:
            for raw in response.iter_lines(decode_unicode=True):
                if raw is None:
                    continue
                line = raw.strip()
                if line.startswith("event:"):
                    event_name = line.split(":", 1)[1].strip()
                elif line.startswith("data:"):
                    data = line.split(":", 1)[1].strip()
                    try:
                        payload = json.loads(data) if data else {}
                    except ValueError:
                        payload = {"raw": data}
                    if event_name:
                        payload.setdefault("event", event_name)
                    yield payload
        finally:
            response.close()

    def rebuild_knowledge(self) -> Any:
        return self.post("/jobs", {"task": "refresh_knowledge_index"})
