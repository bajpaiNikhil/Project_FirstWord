"""Minimal stdlib OpenAI-compatible chat client for the synthetic generator.

Works with an OpenAI-style /v1/chat/completions endpoint (Bifrost, vLLM, LM Studio,
Ollama). Secrets are passed in memory and never logged or stored in artifacts.
"""
from __future__ import annotations

import contextlib
import json
import os
import re
import subprocess
import tempfile
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Any, Callable


class ChatCompletionError(RuntimeError):
    """Raised when the teacher endpoint cannot produce a usable completion."""


class OpenCodeQuotaError(RuntimeError):
    """Raised when OpenCode reports the free-model usage limit is exhausted."""


@dataclass
class ChatClient:
    base_url: str
    api_key: str
    model: str
    timeout: int = 1200
    max_retries: int = 3
    reasoning_effort: str | None = None
    usage_callback: Callable[[dict[str, Any]], None] | None = None
    extra_headers: dict[str, str] = field(default_factory=dict)
    bifrost_header: bool = True
    fatal_errors: bool = False

    def __post_init__(self) -> None:
        self.base_url = self.base_url.rstrip("/")
        if not self.base_url:
            raise ValueError("base_url is required")
        if not self.api_key:
            raise ValueError("api_key is required")
        if not self.model:
            raise ValueError("model is required")

    @classmethod
    def from_env(cls, model: str) -> "ChatClient":
        base = (
            os.environ.get("SYNTHETIC_BASE_URL")
            or os.environ.get("BIFROST_BASE_URL")
            or os.environ.get("OPENAI_BASE_URL")
        )
        key = (
            os.environ.get("SYNTHETIC_API_KEY")
            or os.environ.get("BIFROST_API_KEY")
            or os.environ.get("OPENAI_API_KEY")
        )
        if not base or not key:
            raise ValueError(
                "set SYNTHETIC_BASE_URL and SYNTHETIC_API_KEY (or BIFROST_BASE_URL/BIFROST_API_KEY)"
            )
        return cls(base_url=base, api_key=key, model=model)

    def __repr__(self) -> str:
        return (
            f"ChatClient(base_url={self.base_url!r}, model={self.model!r}, "
            f"api_key=<redacted>, reasoning_effort={self.reasoning_effort!r})"
        )

    def _headers(self) -> dict[str, str]:
        # Bifrost accepts a virtual key in x-bf-vk; standard OpenAI-compatible servers use
        # Authorization: Bearer. Sending both keeps the client portable; error messages
        # never include headers.
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.api_key}",
        }
        if self.bifrost_header:
            headers["x-bf-vk"] = self.api_key
        headers.update(self.extra_headers)
        return headers

    def chat(
        self,
        messages: list[dict[str, str]],
        *,
        temperature: float = 0.0,
        max_tokens: int = 8000,
        usage_label: str = "",
    ) -> str:
        """POST /chat/completions and return the assistant text content."""
        url = self.base_url + "/chat/completions"
        body: dict[str, object] = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if self.reasoning_effort:
            body["reasoning_effort"] = self.reasoning_effort
        data = json.dumps(body).encode("utf-8")
        last: Exception | None = None
        for attempt in range(self.max_retries + 1):
            req = urllib.request.Request(url, data=data, headers=self._headers(), method="POST")
            try:
                with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                    payload = json.load(resp)
                choices = payload.get("choices") or []
                message = choices[0].get("message", {}) if choices else {}
                content = message.get("content") or ""
                if not isinstance(content, str):
                    msg = "teacher returned non-string content"
                    if self.fatal_errors:
                        raise OpenCodeQuotaError(msg)
                    raise ChatCompletionError(msg)
                content = re.sub(r"(?s)^.*?<think>", "", content).replace("</think>", "").strip()
                if not content:
                    msg = "teacher returned empty content"
                    if self.fatal_errors:
                        raise OpenCodeQuotaError(msg)
                    raise ChatCompletionError(msg)
                if self.usage_callback:
                    try:
                        self.usage_callback(
                            {
                                "label": usage_label,
                                "usage": payload.get("usage") or {},
                                "response_chars": len(content),
                                "finish_reason": (
                                    choices[0].get("finish_reason")
                                    if choices
                                    else None
                                ),
                            }
                        )
                    except Exception:
                        pass
                return content
            except urllib.error.HTTPError as e:
                detail = ""
                try:
                    detail = e.read().decode("utf-8", errors="replace")[:300]
                except Exception:
                    pass
                if e.code in (400, 401, 403, 404):
                    # Never include request headers/keys in errors.
                    msg = f"HTTP {e.code} from teacher endpoint: {detail}"
                    if self.fatal_errors:
                        raise OpenCodeQuotaError(msg) from None
                    raise ChatCompletionError(msg) from None
                last = ChatCompletionError(f"HTTP {e.code} from teacher endpoint: {detail}")
            except (TimeoutError, OSError, ValueError, json.JSONDecodeError) as e:
                last = ChatCompletionError(f"teacher request failed: {type(e).__name__}: {str(e)[:200]}")
            if attempt < self.max_retries:
                time.sleep(min(20, 2 * (2**attempt)))
        if self.fatal_errors and last:
            raise OpenCodeQuotaError(str(last)) from None
        raise last or ChatCompletionError("teacher request failed")


_OPENCODE_LOCKS_GUARD = threading.Lock()
_OPENCODE_MODEL_LOCKS: dict[tuple[str, str, str | None], threading.Lock] = {}


def _opencode_model_lock(binary: str, model: str, variant: str | None) -> threading.Lock:
    key = (binary, model, variant)
    with _OPENCODE_LOCKS_GUARD:
        lock = _OPENCODE_MODEL_LOCKS.get(key)
        if lock is None:
            lock = threading.Lock()
            _OPENCODE_MODEL_LOCKS[key] = lock
        return lock


def parse_opencode_models(
    specs: str | list[str] | tuple[str, ...],
) -> tuple[tuple[str, str | None], ...]:
    """Parse comma-separated model[:variant] specs into (model, variant)."""
    raw = [p for p in specs.split(",") if p.strip()] if isinstance(specs, str) else list(specs)
    out: list[tuple[str, str | None]] = []
    for item in raw:
        item = str(item).strip()
        if not item:
            continue
        if ":" in item:
            model, variant = item.rsplit(":", 1)
            model, variant = model.strip(), (variant.strip() or None)
        else:
            model, variant = item, None
        if model:
            out.append((model, variant))
    if not out:
        raise ValueError("at least one OpenCode model is required")
    return tuple(out)


class OpenCodeClient:
    """Run free OpenCode models through the `opencode run` process wrapper.

    A model list is primary + fallbacks; a timeout/error cools down that model
    and the next attempt uses the next model in the same chat call.
    """

    def __init__(
        self,
        models: str | list[str] | tuple[str, ...],
        *,
        timeout: int = 120,
        max_rounds: int = 1,
        binary: str = "opencode",
        directory: str = "/tmp",
        config_dir: str | None = None,
        cooldown_seconds: int = 300,
        usage_callback: Callable[[dict[str, Any]], None] | None = None,
    ) -> None:
        self.models = parse_opencode_models(models)
        self.timeout = max(1, int(timeout))
        self.max_rounds = max(1, int(max_rounds))
        self.binary = binary
        self.directory = directory
        if config_dir is None:
            config_dir = os.path.join(
                tempfile.gettempdir(), "firstword-opencode-config"
            )
        os.makedirs(config_dir, exist_ok=True)
        self.config_dir = config_dir
        self._env = os.environ.copy()
        self._env["OPENCODE_CONFIG_DIR"] = config_dir
        self.cooldown_seconds = cooldown_seconds
        self.usage_callback = usage_callback
        self.model = ",".join(
            model + (f":{variant}" if variant else "")
            for model, variant in self.models
        )
        self.last_model_used: str | None = None
        self.last_variant_used: str | None = None
        self._lock = threading.Lock()
        self._failed_until: dict[tuple[str, str | None], float] = {}

    def _ordered_models(self) -> list[tuple[str, str | None]]:
        with self._lock:
            now = time.time()
            ready = [m for m in self.models if self._failed_until.get(m, 0) <= now]
            cooling = [m for m in self.models if self._failed_until.get(m, 0) > now]
        return ready + cooling

    def _mark_failed(self, model: str, variant: str | None) -> None:
        with self._lock:
            self._failed_until[(model, variant)] = time.time() + self.cooldown_seconds

    def _clear_failed(self, model: str, variant: str | None) -> None:
        with self._lock:
            self._failed_until.pop((model, variant), None)

    @staticmethod
    def _is_quota_error(text: str) -> bool:
        lowered = text.lower()
        return (
            "freeusagelimiterror" in lowered
            or "free usage limit reached" in lowered
            or "free-limit" in lowered
        )

    @staticmethod
    def _extract_response(stdout: str) -> tuple[str, str | None, dict[str, Any]]:
        events: list[dict[str, Any]] = []
        for line in stdout.splitlines():
            line = line.strip()
            if not line.startswith("{"):
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(obj, dict):
                events.append(obj)
        texts = [
            str(e.get("part", {}).get("text", ""))
            for e in events
            if e.get("type") == "text"
        ]
        texts = [t for t in texts if t]
        text = texts[-1].strip() if texts else ""
        text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
        text = re.sub(r"\s*```$", "", text).strip()
        finish: str | None = None
        usage: dict[str, Any] = {}
        for event in events:
            if event.get("type") == "step_finish":
                part = event.get("part") or {}
                finish = part.get("reason") or finish
                usage = part.get("tokens") or usage
        return text, finish, usage

    def chat(
        self,
        messages: list[dict[str, str]],
        *,
        temperature: float = 0.0,
        max_tokens: int = 8000,
        usage_label: str = "",
    ) -> str:
        del temperature, max_tokens
        prompt = "\n\n".join(str(m.get("content", "")) for m in messages).strip()
        if not prompt:
            raise ChatCompletionError("empty prompt for OpenCode")
        last_error = "opencode request failed"
        for round_idx in range(self.max_rounds):
            order = self._ordered_models()
            for model, variant in order:
                label = f"{model}:{variant}" if variant else model
                cmd = [
                    self.binary,
                    "run",
                    "--pure",
                    "--format",
                    "json",
                    "--dir",
                    self.directory,
                    "--model",
                    model,
                ]
                if variant:
                    cmd += ["--variant", variant]
                cmd.append(prompt)
                try:
                    lock_ctx = (
                        _opencode_model_lock(self.binary, model, variant)
                        if "free" in model.lower()
                        else contextlib.nullcontext()
                    )
                    with lock_ctx:
                        proc = subprocess.run(
                            cmd,
                            capture_output=True,
                            text=True,
                            timeout=self.timeout,
                            env=self._env,
                        )
                except subprocess.TimeoutExpired as exc:
                    out = exc.stdout or ""
                    err = exc.stderr or ""
                    if isinstance(out, bytes):
                        out = out.decode("utf-8", errors="replace")
                    if isinstance(err, bytes):
                        err = err.decode("utf-8", errors="replace")
                    if self._is_quota_error(out + "\n" + err):
                        raise OpenCodeQuotaError(
                            "OpenCode free usage limit reached"
                        ) from None
                    last_error = f"opencode timeout ({label}, {self.timeout}s)"
                    self._mark_failed(model, variant)
                    continue
                except OSError as exc:
                    last_error = f"opencode launch failed: {type(exc).__name__}"
                    self._mark_failed(model, variant)
                    continue
                if proc.returncode != 0:
                    detail = (proc.stderr or proc.stdout or "").strip()[-200:]
                    if self._is_quota_error(
                        (proc.stdout or "") + "\n" + (proc.stderr or "")
                    ):
                        raise OpenCodeQuotaError(
                            "OpenCode free usage limit reached"
                        ) from None
                    last_error = f"opencode exit {proc.returncode} ({label}): {detail}"
                    self._mark_failed(model, variant)
                    continue
                text, finish, tokens = self._extract_response(proc.stdout)
                if not text:
                    last_error = f"opencode empty response ({label})"
                    self._mark_failed(model, variant)
                    continue
                self._clear_failed(model, variant)
                with self._lock:
                    self.last_model_used = label
                    self.last_variant_used = variant
                if self.usage_callback:
                    try:
                        self.usage_callback(
                            {
                                "label": usage_label,
                                "model": label,
                                "usage": {
                                    "prompt_tokens": int(tokens.get("input") or 0),
                                    "completion_tokens": int(tokens.get("output") or 0),
                                    "reasoning_tokens": int(tokens.get("reasoning") or 0),
                                    "total_tokens": int(tokens.get("total") or 0),
                                },
                                "response_chars": len(text),
                                "finish_reason": finish,
                            }
                        )
                    except Exception:
                        pass
                return text
            if round_idx + 1 < self.max_rounds:
                time.sleep(1)
        raise ChatCompletionError(last_error)
