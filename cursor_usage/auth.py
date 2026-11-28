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
API_PROBE_URL = "https://api2.cursor.sh/aiserver.v1.DashboardService/GetCurrentPeriodUsage"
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


def _normalize_secret(value: str | None) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    # SQLite / JSON sometimes stores the JWT as a quoted string.
    if (text.startswith('"') and text.endswith('"')) or (text.startswith("'") and text.endswith("'")):
        text = text[1:-1].strip()
    # Cookie-style WorkOS values look like "user_xxx::jwt" or "user_xxx%3A%3Ajwt".
    if "%3A%3A" in text:
        text = text.replace("%3A%3A", "::")
    if "::" in text:
        text = text.split("::", 1)[1].strip()
    return text or None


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
            return _normalize_secret(str(value))
        except sqlite3.Error:
            continue
        finally:
            conn.close()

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
    return _normalize_secret((completed.stdout or "").strip())


def _read_auth_json(path: Path) -> AuthSession | None:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(payload, dict):
        return None
    access = _normalize_secret(
        str(
            payload.get("accessToken")
            or payload.get("access_token")
            or payload.get("token")
            or ""
        )
    )
    if not access:
        return None
    refresh = _normalize_secret(
        str(payload.get("refreshToken") or payload.get("refresh_token") or "")
    )
    email_raw = payload.get("email") or payload.get("cachedEmail")
    email = str(email_raw).strip() if isinstance(email_raw, str) and email_raw.strip() else None
    return AuthSession(
        access_token=access,
        refresh_token=refresh,
        email=email,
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
    return _normalize_secret((completed.stdout or "").strip())


def _jwt_payload(token: str) -> dict | None:
    token = _normalize_secret(token) or ""
    parts = token.split(".")
    if len(parts) < 2:
        return None
    payload = parts[1]
    # Prefer URL-safe, then standard base64.
    for decoder in (base64.urlsafe_b64decode, base64.b64decode):
        try:
            padded = payload + "=" * (-len(payload) % 4)
            data = json.loads(decoder(padded.encode("ascii")))
            return data if isinstance(data, dict) else None
        except (ValueError, json.JSONDecodeError, OSError):
            continue
    return None


def jwt_expiry(token: str) -> int | None:
    data = _jwt_payload(token)
    if not data or "exp" not in data:
        return None
    try:
        return int(data["exp"])
    except (TypeError, ValueError):
        return None


def jwt_shape(token: str) -> str:
    token = _normalize_secret(token) or ""
    parts = token.split(".")
    if len(parts) == 3 and all(parts):
        return "jwt"
    if len(token) > 20:
        return f"opaque({len(token)} chars)"
    return "empty/short"


def token_needs_refresh(token: str, skew_seconds: int = REFRESH_SKEW_SECONDS) -> bool:
    exp = jwt_expiry(token)
    if exp is None:
        return False
    return exp - int(time.time()) <= skew_seconds


def refresh_access_token(refresh_token: str) -> str | None:
    refresh_token = _normalize_secret(refresh_token) or ""
    if not refresh_token:
        return None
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
    return _normalize_secret(str(payload.get("access_token") or ""))


def probe_api(access_token: str, client_type: str = "ide") -> tuple[bool, str]:
    """Return (ok, detail) for a GetCurrentPeriodUsage call. Never includes the token."""
    access_token = _normalize_secret(access_token) or ""
    body = b"{}"
    request = urllib.request.Request(
        API_PROBE_URL,
        data=body,
        method="POST",
        headers={
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json",
            "Connect-Protocol-Version": "1",
            "x-cursor-client-type": client_type,
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            raw = response.read().decode("utf-8")
            payload = json.loads(raw) if raw else {}
    except urllib.error.HTTPError as exc:
        detail = ""
        try:
            detail = exc.read().decode("utf-8", errors="ignore")[:160]
        except OSError:
            detail = ""
        return False, f"HTTP {exc.code}" + (f" {detail}" if detail else "")
    except urllib.error.URLError as exc:
        return False, f"network error: {exc.reason}"
    except (json.JSONDecodeError, OSError) as exc:
        return False, f"bad response: {exc}"

    if not isinstance(payload, dict):
        return False, "unexpected payload type"
    plan = payload.get("planUsage")
    if isinstance(plan, dict):
        total = plan.get("totalPercentUsed")
        return True, f"ok (totalPercentUsed={total})"
    return True, "ok (no planUsage field)"


def iter_auth_sessions() -> list[AuthSession]:
    """All discovered sessions, preferred order first."""
    sessions: list[AuthSession] = []
    seen_tokens: set[str] = set()

    def add(session: AuthSession | None) -> None:
        if session is None:
            return
        token = session.access_token
        if token in seen_tokens:
            return
        seen_tokens.add(token)
        sessions.append(session)

    env = _normalize_secret(
        os.environ.get("CURSOR_ACCESS_TOKEN") or os.environ.get("CURSOR_SESSION_TOKEN")
    )
    if env:
        add(
            AuthSession(
                access_token=env,
                refresh_token=_normalize_secret(os.environ.get("CURSOR_REFRESH_TOKEN")),
                email=os.environ.get("CURSOR_EMAIL"),
                source="env",
            )
        )

    db_path = find_state_db()
    if db_path is not None:
        access = _read_item(db_path, "cursorAuth/accessToken")
        if access:
            add(
                AuthSession(
                    access_token=access,
                    refresh_token=_read_item(db_path, "cursorAuth/refreshToken"),
                    email=_read_item(db_path, "cursorAuth/cachedEmail"),
                    source=f"state.vscdb:{db_path}",
                )
            )

    auth_json = find_auth_json()
    if auth_json is not None:
        add(_read_auth_json(auth_json))

    keychain_access = _read_keychain("cursor-access-token")
    if keychain_access:
        add(
            AuthSession(
                access_token=keychain_access,
                refresh_token=_read_keychain("cursor-refresh-token"),
                source="keychain:cursor-access-token",
            )
        )

    return sessions


def load_auth_session() -> AuthSession | None:
    sessions = iter_auth_sessions()
    return sessions[0] if sessions else None


def ensure_fresh_session(session: AuthSession) -> AuthSession:
    """Refresh the access token in-memory when it is expired or near expiry."""
    if not token_needs_refresh(session.access_token):
        # If we cannot read exp, still try a proactive refresh when we have a refresh token
        # and a later API probe fails — handled by callers.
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


def resolve_working_session() -> tuple[AuthSession | None, list[str]]:
    """Pick the first session that can call the usage API. Returns notes for doctor."""
    notes: list[str] = []
    for session in iter_auth_sessions():
        candidate = ensure_fresh_session(session)
        for client_type in ("ide", "cli"):
            ok, detail = probe_api(candidate.access_token, client_type=client_type)
            notes.append(f"probe {candidate.source} as {client_type}: {detail}")
            if ok:
                candidate.source = f"{candidate.source}({client_type})"
                return candidate, notes
        if candidate.refresh_token:
            refreshed = refresh_access_token(candidate.refresh_token)
            if refreshed:
                ok, detail = probe_api(refreshed, client_type="ide")
                notes.append(f"probe {candidate.source}+forced-refresh as ide: {detail}")
                if ok:
                    return (
                        AuthSession(
                            access_token=refreshed,
                            refresh_token=candidate.refresh_token,
                            email=candidate.email,
                            source=candidate.source + "+forced-refresh(ide)",
                        ),
                        notes,
                    )
    return None, notes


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
        _normalize_secret(
            os.environ.get("CURSOR_ACCESS_TOKEN") or os.environ.get("CURSOR_SESSION_TOKEN")
        )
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
        lines.append(f"  accessToken: {'yes' if access else 'missing'} ({jwt_shape(access or '')})")
        lines.append(f"  refreshToken: {'yes' if refresh else 'missing'}")
        lines.append(f"  cachedEmail: {email or 'missing'}")
        if access:
            exp = jwt_expiry(access)
            payload = _jwt_payload(access) or {}
            if exp is None:
                lines.append(
                    "  accessToken exp: unknown"
                    + (f" (claims: {', '.join(sorted(payload)[:8])})" if payload else "")
                )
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
    lines.append(
        f"keychain cursor-access-token: {'yes' if keychain else 'no'}"
        + (f" ({jwt_shape(keychain)})" if keychain else "")
    )

    sessions = iter_auth_sessions()
    working, notes = resolve_working_session()
    lines.append("")
    lines.append("API probes:")
    if notes:
        lines.extend(f"  {note}" for note in notes)
    else:
        lines.append("  (no sessions to probe)")

    lines.append("")
    if not sessions:
        lines.append("RESULT: no session found")
        lines.append("Fix: open Cursor desktop, sign out/in, then re-run doctor.")
        lines.append("Or run: agent login / cursor-agent login")
    elif working is None:
        lines.append("RESULT: session files found but API rejected them")
        lines.append("Fix: in Cursor desktop, sign out and sign back in, then re-run doctor.")
        lines.append("Also try: agent login")
    else:
        lines.append(f"RESULT: live API ok via {working.source}")
        if working.email:
            lines.append(f"email: {working.email}")
    return lines
