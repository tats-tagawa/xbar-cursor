"""Read Cursor session credentials from the local IDE state database."""

from __future__ import annotations

import os
import sqlite3
from pathlib import Path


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
    # Deduplicate while preserving order
    seen: set[str] = set()
    unique: list[Path] = []
    for path in paths:
        key = str(path)
        if not key or key in seen:
            continue
        seen.add(key)
        unique.append(path)
    return unique


def find_state_db() -> Path | None:
    for path in state_db_candidates():
        if path.is_file():
            return path
    return None


def _read_item(db_path: Path, key: str) -> str | None:
    uri = f"file:{db_path}?mode=ro"
    try:
        conn = sqlite3.connect(uri, uri=True, timeout=2)
    except sqlite3.Error:
        return None
    try:
        row = conn.execute(
            "SELECT value FROM ItemTable WHERE key = ?",
            (key,),
        ).fetchone()
        if not row:
            return None
        value = row[0]
        if isinstance(value, bytes):
            value = value.decode("utf-8", errors="ignore")
        text = str(value).strip()
        return text or None
    except sqlite3.Error:
        return None
    finally:
        conn.close()


def read_access_token(db_path: Path | None = None) -> str | None:
    """Return the Cursor bearer token, or None if unavailable."""
    env = os.environ.get("CURSOR_ACCESS_TOKEN") or os.environ.get("CURSOR_SESSION_TOKEN")
    if env:
        return env.strip() or None

    path = db_path or find_state_db()
    if path is None:
        return None
    return _read_item(path, "cursorAuth/accessToken")


def read_cached_email(db_path: Path | None = None) -> str | None:
    path = db_path or find_state_db()
    if path is None:
        return None
    return _read_item(path, "cursorAuth/cachedEmail")
