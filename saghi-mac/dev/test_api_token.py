#!/usr/bin/env python3
"""
Token auth on the local HTTP API (saghi/api.py + saghi/api_token.py).

Uses a stub engine (no model) and FastAPI's TestClient. Run:
    QT_QPA_PLATFORM=offscreen PYTHONPATH=. SAGHI_DATA_DIR=$(mktemp -d) python3 dev/test_api_token.py
"""

from __future__ import annotations

import os
import stat
import subprocess
import sys
from pathlib import Path

assert os.environ.get("SAGHI_DATA_DIR"), "Run with SAGHI_DATA_DIR set to a scratch directory"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi.testclient import TestClient  # noqa: E402

from saghi import api, api_token  # noqa: E402


class StubEngine:
    is_loaded = False
    device = None
    stack_path = None


_checks = 0


def check(cond: bool, msg: str) -> None:
    global _checks
    assert cond, f"FAILED: {msg}"
    _checks += 1
    print(f"ok: {msg}")


app = api.create_app(engine=StubEngine())
BASE = "http://127.0.0.1:17865"
client = TestClient(app, base_url=BASE)

# ---- token file ----
token = api_token.get_token()
tp = api_token.token_path()
check(tp.exists(), "token file is created on first use")
check(stat.S_IMODE(tp.stat().st_mode) == 0o600, "token file mode is 0600")
check(len(token) >= 43, "token is 32 random bytes, urlsafe base64")
check(api_token.get_token() == token, "token is stable between reads")
os.chmod(tp, 0o644)
api_token.get_token()
check(stat.S_IMODE(tp.stat().st_mode) == 0o600, "a loosened mode is tightened again")

auth = {"Authorization": f"Bearer {token}"}

# ---- health is open and minimal ----
r = client.get("/api/health")
check(r.status_code == 200 and r.json() == {"status": "ok"}, "health is open and returns only status")

# ---- 401 / 200 ----
for path in ("/api/history", "/api/latest", "/api/docs", "/api/openapi.json"):
    check(client.get(path).status_code == 401, f"{path} without a token is 401")
check(client.get("/api/history", headers={"Authorization": "Bearer wrong"}).status_code == 401, "wrong token is 401")
check(client.get("/api/history", headers={"Authorization": token}).status_code == 401, "token without Bearer scheme is 401")
check(client.post("/api/transcribe", files={"file": ("a.wav", b"x")}).status_code == 401, "transcribe without a token is 401")
r = client.get("/api/history", headers=auth)
check(r.status_code == 200 and "results" in r.json(), "history with the token is 200")
check(client.get("/api/latest", headers=auth).status_code in (200, 404), "latest with the token passes auth")
check(client.get("/api/docs", headers=auth).status_code == 200, "docs with the token is 200")

# ---- Host / Origin ----
check(client.get("/api/history", headers={**auth, "Host": "evil.example:17865"}).status_code == 403, "foreign Host is 403")
check(client.get("/api/health", headers={"Host": "evil.example"}).status_code == 403, "foreign Host is 403 on health too")
check(client.get("/api/history", headers={**auth, "Host": "localhost:17865"}).status_code == 200, "localhost Host is allowed")
check(client.get("/api/history", headers={**auth, "Origin": "http://evil.example"}).status_code == 403, "Origin header is 403")
check(client.get("/api/history", headers={**auth, "Origin": "null"}).status_code == 403, "Origin: null is 403")
check(client.get("/api/health", headers={"Origin": "http://127.0.0.1:17865"}).status_code == 403, "Origin is 403 on health too")

# ---- rotation ----
new = api_token.rotate_token()
check(new != token, "rotate gives a new token")
check(stat.S_IMODE(tp.stat().st_mode) == 0o600, "token file is still 0600 after rotation")
check(client.get("/api/history", headers=auth).status_code == 401, "old token stops working after rotation")
check(client.get("/api/history", headers={"Authorization": f"Bearer {new}"}).status_code == 200, "new token works without a restart")

# ---- CLI ----
env = {**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parent.parent)}
out = subprocess.run([sys.executable, "-m", "saghi.cli", "token"], capture_output=True, text=True, env=env)
check(out.returncode == 0 and out.stdout.strip() == new, "cli token prints the current token")
out = subprocess.run([sys.executable, "-m", "saghi.cli", "token", "--rotate"], capture_output=True, text=True, env=env)
check(out.returncode == 0 and out.stdout.strip() == api_token.get_token() != new, "cli token --rotate replaces it")

print(f"ALL PASSED ({_checks} checks)")
