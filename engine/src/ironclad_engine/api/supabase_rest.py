"""Small Supabase client for the engine: sign-in (Auth) and database (REST).

Only the public publishable/anon key and the signed-in user's own token
are used, so Supabase's Row Level Security applies to every request
(decision D5). No service_role / secret key is ever used here.
"""
from __future__ import annotations

import base64
import json
import os
from pathlib import Path
from typing import Any, Optional

import httpx

from ..paths import ENV_FILE

ENV_PATH = ENV_FILE


def load_env_file(path: Path = ENV_PATH) -> None:
    """Read KEY=value lines from engine/.env. Real environment variables win."""
    if not path.is_file():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key, value = key.strip(), value.strip().strip('"').strip("'")
        if key and value and key not in os.environ:
            os.environ[key] = value


class SupabaseError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


def settings() -> tuple[str, str]:
    url = os.environ.get("SUPABASE_URL", "").strip().rstrip("/")
    # A common copy-paste mistake: the REST address instead of the project
    # address. https://x.supabase.co/rest/v1 -> https://x.supabase.co
    for suffix in ("/rest/v1", "/auth/v1"):
        if url.endswith(suffix):
            url = url[: -len(suffix)]
    key = (os.environ.get("SUPABASE_PUBLISHABLE_KEY")
           or os.environ.get("SUPABASE_ANON_KEY") or "").strip()
    return url, key


def configured() -> bool:
    url, key = settings()
    return bool(url and key)


def _message(res: httpx.Response) -> str:
    try:
        data = res.json()
    except ValueError:
        return f"Supabase error {res.status_code}."
    if isinstance(data, dict):
        for k in ("msg", "error_description", "message", "error"):
            if data.get(k):
                return str(data[k])[:300]
    return f"Supabase error {res.status_code}."


_CLIENT: Optional[httpx.Client] = None


def _client() -> httpx.Client:
    """One shared connection pool. Re-using the connection saves the slow
    'handshake' (about 1 second) on every call to Supabase."""
    global _CLIENT
    if _CLIENT is None:
        _CLIENT = httpx.Client(timeout=15, limits=httpx.Limits(keepalive_expiry=60))
    return _CLIENT


def warm_up() -> None:
    """Open the connection in advance. Problems are ignored here."""
    try:
        request("GET", "/auth/v1/health")
    except SupabaseError:
        pass


def request(
    method: str,
    path: str,
    *,
    token: Optional[str] = None,
    json_body: Any = None,
    params: Optional[dict[str, str]] = None,
    prefer: Optional[str] = None,
) -> Any:
    """Call Supabase. Raises SupabaseError with a short message on failure."""
    url, key = settings()
    if not (url and key):
        raise SupabaseError(503, "Supabase is not set up on the server. See engine/.env.example.")
    headers = {"apikey": key}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if prefer:
        headers["Prefer"] = prefer
    try:
        res = _client().request(method, url + path, headers=headers, json=json_body,
                                params=params)
    except httpx.HTTPError as exc:
        raise SupabaseError(503, "Cannot reach Supabase. Check the internet connection.") from exc
    if res.status_code >= 400:
        raise SupabaseError(res.status_code, _message(res))
    if res.status_code == 204 or not res.content:
        return None
    return res.json()


def token_claims(token: str) -> dict[str, Any]:
    """Read the claims (user id, email) inside an access token WITHOUT checking it.

    Safe here only because the result is used to narrow database queries
    and for display. Supabase checks the token itself on every database
    request, and its security rules decide what the user may see.
    """
    try:
        part = token.split(".")[1]
        part += "=" * (-len(part) % 4)
        claims = json.loads(base64.urlsafe_b64decode(part))
        if not isinstance(claims, dict) or not claims.get("sub"):
            raise ValueError("no user id")
        return claims
    except (IndexError, ValueError) as exc:
        raise SupabaseError(401, "Please log in again.") from exc
