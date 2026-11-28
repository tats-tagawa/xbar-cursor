"""Read Cursor session credentials from IDE DB, CLI auth.json, or Keychain."""

from __future__ import annotations

import base64
import json
import os
import sqlite3
import subprocess
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

AUTH_CLIENT_ID = "KbZUR41cY7W6zRSdpSUJ7I7mLYBKOCmB"
OAUTH_TOKEN_URL = "https://api2.cursor.sh/oauth/token"
REFRESH_SKEW_SECONDS = 120


@dataclass
class AuthSession:
    access_token: str
    refresh_token: str | None = None
    email: str | None = None
    source: str = "unknown"


def state_db_candidates() -> list[Path]:
    """Likely state.vscdb paths across macOS, Linux, and Windows."""
    home = Path.home()
    env = os.environ.get("CURSOR_STATE_DB")
    paths: list[Path] = []
    if env:
        paths.append(Path(env).expanduser())
    paths.extend(
        [
            home / "Library/Application Support/Cursor/User/globalStorage/state.vscdb",
            home / ".config/Cursor/User/globalStorage/state.vscdb",
            Path(os.environ.get("APPDATA", "")) / "Cursor/User/globalStorage/state.vscdb",
            home / ".cursor/User/globalStorage/state.vscdb",
        ]
    )
    return _unique_paths(paths)


def auth_json_candidates() -> list[Path]:
    home = Path.home()
    xdg = Path(os.environ.get("XDG_CONFIG_HOME", home / ".config"))
    env = os.environ.get("CURSOR_AUTH_PATH")
    paths: list[Path] = []
    if env:
        paths.append(Path(env).expanduser())
    paths.extend(
        [
            home / ".cursor/auth.json",
            xdg / "cursor/auth.json",
            Path(os.environ.get("APPDATA", "")) / "Cursor/auth.json",
        ]
    )
    return _unique_paths(paths)


def find_state_db() -> Path | None:
    for path in state_db_candidates():
        if path.is_file():
            return path
    return None


def find_auth_json() -> Path | None:
    for path in auth_json_candidates():
        if path.is_file():
            return path
    return None


def _unique_paths(paths: list[Path]) -> list[Path]:
    seen: set[str] = set()
    unique: list[Path] = []
    for path in paths:
        key = str(path)
        if not key or key in seen:
            continue
        seen.add(key)
        unique.append(path)
    return unique


def _read_item(db_path: Path, key: str) -> str | None:
    for uri in (f"file:{db_path}?mode=ro", f"file:{db_path}?mode=ro&immutable=1"):
        try:
            conn = sqlite3.connect(uri, uri=True, timeout=2)
        except sqlite3.Error:
            continue
        try:
            row = conn.execute(
                "SELECT value FROM ItemTable WHERE key = ?",
                (key,),
            ).fetchone()
            if not row:
                continue
            value = row[0]
            if isinstance(value, bytes):
                value = value.decode("utf-8", errors="ignore")
            text = str(value).strip()
            if text:
                return text
        except sqlite3.Error:
            continue
        finally:
            conn.close()

    # Fallback: system sqlite3 CLI (helps when the Python build lacks URI/WAL support).
    try:
        completed = subprocess.run(
            [
                "sqlite3",
                str(db_path),
                f"SELECT value FROM ItemTable WHERE key = '{key.replace(chr(39), '')}';",
            ],
            check=False,
            capture_output=True,
            text=True,
            timeout=5,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    text = (completed.stdout or "").strip()
    return text or None


def _read_auth_json(path: Path) -> AuthSession | None:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(payload, dict):
        return None
    access = (
        payload.get("accessToken")
        or payload.get("access_token")
        or payload.get("token")
    )
    if not isinstance(access, str) or not access.strip():
        return None
    refresh = payload.get("refreshToken") or payload.get("refresh_token")
    email = payload.get("email") or payload.get("cachedEmail")
    return AuthSession(
        access_token=access.strip(),
        refresh_token=str(refresh).strip() if isinstance(refresh, str) and refresh.strip() else None,
        email=str(email).strip() if isinstance(email, str) and email.strip() else None,
        source=f"auth.json:{path}",
    )


def _read_keychain(service: str) -> str | None:
    if os.name == "nt":
        return None
    try:
        completed = subprocess.run(
            ["security", "find-generic-password", "-s", service, "-w"],
            check=False,
            capture_output=True,
            text=True,
            timeout=5,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if completed.returncode != 0:
        return None
    text = (completed.stdout or "").strip()
    return text or None


def jwt_expiry(token: str) -> int | None:
    try:
        parts = token.split(".")
        if len(parts) < 2:
            return None
        payload = parts[1] + "=" * (-len(parts[1]) % 4)
        data = json.loads(base64.urlsafe_b64decode(payload.encode("ascii")))
        exp = data.get("exp")
        return int(exp) if exp is not None else None
    except (ValueError, json.JSONDecodeError, OSError):
        return None


def token_needs_refresh(token: str, skew_seconds: int = REFRESH_SKEW_SECONDS) -> bool:
    exp = jwt_expiry(token)
    if exp is None:
        return False
    return exp - int(time.time()) <= skew_seconds


def refresh_access_token(refresh_token: str) -> str | None:
    body = json.dumps(
        {
            "grant_type": "refresh_token",
            "client_id": AUTH_CLIENT_ID,
            "refresh_token": refresh_token,
        }
    ).encode("utf-8")
    request = urllib.request.Request(
        OAUTH_TOKEN_URL,
        data=body,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "x-cursor-client-type": "ide",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, urllib.error.HTTPError, json.JSONDecodeError, OSError):
        return None
    if not isinstance(payload, dict) or payload.get("shouldLogout") is True:
        return None
    access = payload.get("access_token")
    if isinstance(access, str) and access.strip():
        return access.strip()
    return None


def load_auth_session() -> AuthSession | None:
    """Resolve a session from env, IDE DB, CLI auth.json, then Keychain."""
    env = os.environ.get("CURSOR_ACCESS_TOKEN") or os.environ.get("CURSOR_SESSION_TOKEN")
    if env and env.strip():
        refresh_env = os.environ.get("CURSOR_REFRESH_TOKEN")
        return AuthSession(
            access_token=env.strip(),
            refresh_token=refresh_env.strip() if refresh_env else None,
            email=os.environ.get("CURSOR_EMAIL"),
            source="env",
        )

    db_path = find_state_db()
    if db_path is not None:
        access = _read_item(db_path, "cursorAuth/accessToken")
        if access:
            refresh = _read_item(db_path, "cursorAuth/refreshToken")
            email = _read_item(db_path, "cursorAuth/cachedEmail")
            return AuthSession(
                access_token=access,
                refresh_token=refresh,
                email=email,
                source=f"state.vscdb:{db_path}",
            )

    auth_json = find_auth_json()
    if auth_json is not None:
        session = _read_auth_json(auth_json)
        if session is not None:
            return session

    keychain_access = _read_keychain("cursor-access-token")
    if keychain_access:
        return AuthSession(
            access_token=keychain_access,
            refresh_token=_read_keychain("cursor-refresh-token"),
            source="keychain:cursor-access-token",
        )

    return None


def ensure_fresh_session(session: AuthSession) -> AuthSession:
    """Refresh the access token in-memory when it is expired or near expiry."""
    if not token_needs_refresh(session.access_token):
        return session
    if not session.refresh_token:
        return session
    refreshed = refresh_access_token(session.refresh_token)
    if not refreshed:
        return session
    return AuthSession(
        access_token=refreshed,
        refresh_token=session.refresh_token,
        email=session.email,
        source=session.source + "+refresh",
    )


def read_access_token(db_path: Path | None = None) -> str | None:
    """Compatibility helper used by older call sites."""
    if db_path is not None:
        return _read_item(db_path, "cursorAuth/accessToken")
    session = load_auth_session()
    return session.access_token if session else None


def read_cached_email(db_path: Path | None = None) -> str | None:
    if db_path is not None:
        return _read_item(db_path, "cursorAuth/cachedEmail")
    session = load_auth_session()
    return session.email if session else None


def doctor_report() -> list[str]:
    """Human-readable auth diagnostics (never prints the token itself)."""
    lines: list[str] = ["Cursor usage auth doctor", ""]

    env_set = bool(
        (os.environ.get("CURSOR_ACCESS_TOKEN") or os.environ.get("CURSOR_SESSION_TOKEN") or "").strip()
    )
    lines.append(f"CURSOR_ACCESS_TOKEN env: {'set' if env_set else 'not set'}")

    db = find_state_db()
    if db is None:
        lines.append("state.vscdb: not found")
        for candidate in state_db_candidates()[:4]:
            lines.append(f"  checked {candidate}")
    else:
        access = _read_item(db, "cursorAuth/accessToken")
        refresh = _read_item(db, "cursorAuth/refreshToken")
        email = _read_item(db, "cursorAuth/cachedEmail")
        lines.append(f"state.vscdb: {db}")
        lines.append(f"  accessToken: {'yes' if access else 'missing'}")
        lines.append(f"  refreshToken: {'yes' if refresh else 'missing'}")
        lines.append(f"  cachedEmail: {email or 'missing'}")
        if access:
            exp = jwt_expiry(access)
            if exp is None:
                lines.append("  accessToken exp: unknown")
            else:
                remaining = exp - int(time.time())
                lines.append(f"  accessToken exp in: {remaining}s")

    auth_json = find_auth_json()
    if auth_json is None:
        lines.append("auth.json: not found")
    else:
        session = _read_auth_json(auth_json)
        lines.append(f"auth.json: {auth_json}")
        lines.append(f"  accessToken: {'yes' if session else 'missing/unreadable'}")

    keychain = _read_keychain("cursor-access-token")
    lines.append(f"keychain cursor-access-token: {'yes' if keychain else 'no'}")

    session = load_auth_session()
    if session is None:
        lines.append("")
        lines.append("RESULT: no session found")
        lines.append("Fix: open Cursor desktop, sign out/in, then re-run doctor.")
        lines.append("Or run: agent login / cursor-agent login")
    else:
        fresh = ensure_fresh_session(session)
        lines.append("")
        lines.append(f"RESULT: using {fresh.source}")
        if fresh.email:
            lines.append(f"email: {fresh.email}")
        if token_needs_refresh(session.access_token) and fresh.access_token == session.access_token:
            lines.append("WARNING: access token looks expired and refresh failed")
    return lines
