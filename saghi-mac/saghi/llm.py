"""
Local LLM backends for meeting minutes.

Privacy rule: text is only ever sent to 127.0.0.1. Both backends refuse any
other host at construction time, so a bad setting can never leak a transcript.

Backend protocol (see `Backend`):

    complete(prompt, *, json_schema=None, max_tokens=1024) -> str

Backends:
  OllamaBackend(model)      Ollama's local HTTP API (`/api/generate`), the
                            JSON schema goes in `format`, temperature 0.
  LlamaServerBackend(url)   stub for a later bundled llama-server; same API
                            shape (OpenAI-style `/v1/chat/completions`),
                            127.0.0.1 only. Not wired to anything yet.

`detect()` lists the local Ollama models and picks a default by RAM.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Optional, Protocol
from urllib.parse import urlparse

OLLAMA_URL = "http://127.0.0.1:11434"
LLAMA_SERVER_URL = "http://127.0.0.1:8080"
_LOOPBACK = {"127.0.0.1"}
BIG_RAM_GB = 32


class LLMError(RuntimeError):
    """The local model is missing, unreachable or returned garbage."""


class Backend(Protocol):
    def complete(self, prompt: str, *, json_schema: Optional[dict] = None,
                 max_tokens: int = 1024) -> str: ...


def check_local_url(url: str) -> str:
    """Return `url` without a trailing slash, or raise if it is not 127.0.0.1 over http."""
    p = urlparse(url)
    if p.scheme != "http" or p.hostname not in _LOOPBACK or p.username or p.password:
        raise ValueError(f"only http://127.0.0.1 is allowed, got {url!r}")
    return url.rstrip("/")


def _post(url: str, payload: dict, timeout: float) -> dict:
    req = urllib.request.Request(
        url, data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"}, method="POST")
    # No proxies: a system proxy must never see meeting text.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))
    except (urllib.error.URLError, OSError, ValueError) as e:
        raise LLMError(f"local model request failed: {e}") from e


def _get(url: str, timeout: float) -> dict:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(url, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))
    except (urllib.error.URLError, OSError, ValueError) as e:
        raise LLMError(f"local model request failed: {e}") from e


class OllamaBackend:
    def __init__(self, model: str, base_url: str = OLLAMA_URL, timeout: float = 600.0,
                 num_ctx: int = 16384, keep_alive: str = "10m"):
        self.model = model
        self.base_url = check_local_url(base_url)
        self.timeout = timeout
        self.num_ctx = num_ctx
        self.keep_alive = keep_alive

    def complete(self, prompt: str, *, json_schema: Optional[dict] = None,
                 max_tokens: int = 1024) -> str:
        payload = {
            "model": self.model, "prompt": prompt, "stream": False,
            # think=false: with thinking on, Ollama skips the `format` constraint on some
            # Gemma builds and the answer can come back empty or as free text.
            "think": False,
            "keep_alive": self.keep_alive,
            "options": {"temperature": 0, "num_predict": max_tokens, "num_ctx": self.num_ctx},
        }
        if json_schema is not None:
            payload["format"] = json_schema
        out = _post(f"{self.base_url}/api/generate", payload, self.timeout)
        text = out.get("response")
        if not isinstance(text, str):
            raise LLMError("local model returned no text")
        return text

    def unload(self) -> None:
        """Free the model's memory now (keep_alive 0) so dictation keeps its RAM."""
        try:
            _post(f"{self.base_url}/api/generate",
                  {"model": self.model, "keep_alive": 0}, 30.0)
        except LLMError:
            pass  # nothing loaded or Ollama gone: nothing to free


class LlamaServerBackend:
    """Stub for a future bundled llama-server (OpenAI-compatible, loopback only)."""

    def __init__(self, url: str = LLAMA_SERVER_URL, timeout: float = 600.0):
        self.base_url = check_local_url(url)
        self.timeout = timeout

    def complete(self, prompt: str, *, json_schema: Optional[dict] = None,
                 max_tokens: int = 1024) -> str:
        payload = {
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0, "max_tokens": max_tokens, "stream": False,
        }
        if json_schema is not None:
            payload["response_format"] = {
                "type": "json_schema", "json_schema": {"name": "out", "schema": json_schema}}
        out = _post(f"{self.base_url}/v1/chat/completions", payload, self.timeout)
        try:
            return out["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as e:
            raise LLMError("llama-server returned no text") from e

    def unload(self) -> None:
        """The bundled server will simply be stopped by its owner."""


@dataclass
class Detected:
    models: list = field(default_factory=list)   # allowed local Ollama models
    default: Optional[str] = None
    ram_gb: float = 0.0


def ram_gb() -> float:
    try:
        return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 1024 ** 3
    except (ValueError, OSError, AttributeError):
        return 0.0


def _is_gemma(name: str) -> bool:
    return "gemma" in name.lower()


def _is_big(name: str) -> bool:
    n = name.lower()
    return any(t in n for t in ("26b", "27b", "31b", "32b"))


def _is_small(name: str) -> bool:
    n = name.lower()
    return any(t in n for t in ("e4b", "e2b", "4b", "3b"))


def allowed_models(models: list, ram: float) -> list:
    """Gemma models this Mac may run: the 26B class only from 32 GB up."""
    return [m for m in models if _is_gemma(m) and (ram >= BIG_RAM_GB or not _is_big(m))]


def pick_default(models: list, ram: float) -> Optional[str]:
    """E4B-class first (fast, fits next to dictation); 26B only as a 32 GB+ fallback."""
    ok = allowed_models(models, ram)
    for m in ok:
        if "e4b" in m.lower():
            return m
    for m in ok:
        if _is_small(m):
            return m
    return ok[0] if ok else None


def detect(base_url: Optional[str] = None, ram: Optional[float] = None,
           timeout: float = 3.0) -> Detected:
    """List local Ollama models and the default pick. Never raises: no Ollama -> empty."""
    r = ram_gb() if ram is None else ram
    try:
        tags = _get(f"{check_local_url(base_url or OLLAMA_URL)}/api/tags", timeout)
    except LLMError:
        return Detected([], None, r)
    names = [m.get("name", "") for m in tags.get("models", []) if m.get("name")]
    return Detected(allowed_models(names, r), pick_default(names, r), r)


def list_models(base_url: Optional[str] = None, timeout: float = 2.0) -> Optional[list]:
    """Every local Ollama model as [{"name", "size"}] (size in bytes, 0 if unknown).

    None means Ollama is not reachable (not running); [] means it runs with no models.
    Never raises. Loopback only, short timeout, so it is safe to call from a worker thread.
    """
    try:
        tags = _get(f"{check_local_url(base_url or OLLAMA_URL)}/api/tags", timeout)
    except (LLMError, ValueError):
        return None
    out = []
    for m in tags.get("models", []):
        name = m.get("name") if isinstance(m, dict) else None
        if name:
            size = m.get("size")
            out.append({"name": name, "size": size if isinstance(size, int) and size > 0 else 0})
    return out
