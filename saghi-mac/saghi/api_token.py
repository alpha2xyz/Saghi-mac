"""
Token for the local HTTP API.

One random token, stored as a plain file in the data dir (mode 0600). It is
deliberately NOT in the Keychain: the app is used every day and a Keychain
prompt on the API path would be a regression. The file is readable only by
the current macOS user, which is the same trust boundary as the history DB.

No fastapi/uvicorn imports here, so `saghi.cli token` stays cheap.
"""

from __future__ import annotations

import hmac
import os
import secrets
from pathlib import Path
from typing import Optional

from . import paths

TOKEN_FILENAME = "api_token"


def token_path() -> Path:
    return paths.data_dir() / TOKEN_FILENAME


def _write_private(path: Path, token: str) -> None:
    """Atomically write `token` to `path` with mode 0600 (never world-readable, even briefly)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + f".tmp{os.getpid()}")
    fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        with os.fdopen(fd, "w") as f:
            f.write(token + "\n")
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def _new_token() -> str:
    return secrets.token_urlsafe(32)


def rotate_token() -> str:
    """Replace the stored token with a fresh one and return it."""
    token = _new_token()
    _write_private(token_path(), token)
    return token


def get_token() -> str:
    """Return the stored token, creating it on first use. Re-tightens the mode if it drifted."""
    path = token_path()
    try:
        token = path.read_text().strip()
    except FileNotFoundError:
        token = ""
    if not token:
        return rotate_token()
    if (path.stat().st_mode & 0o777) != 0o600:
        os.chmod(path, 0o600)
    return token


def check_token(presented: Optional[str]) -> bool:
    """Constant-time comparison against the stored token."""
    if not presented:
        return False
    return hmac.compare_digest(presented.encode("utf-8"), get_token().encode("utf-8"))
