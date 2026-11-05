"""Explicit same-origin HTTP configuration and bounded local rate limits."""

import os
import re
import threading
import time
from dataclasses import dataclass, field
from urllib.parse import urlsplit


@dataclass(frozen=True)
class HttpSettings:
    origin: str
    snapshot_id: str
    csrf_secret: bytes = field(repr=False)
    allow_insecure_localhost: bool = False
    requests_per_minute: int = 60
    creations_per_minute: int = 10

    def __post_init__(self):
        parsed = urlsplit(self.origin)
        host = parsed.hostname
        port = parsed.port  # Reject malformed ports instead of guessing.
        if type(self.allow_insecure_localhost) is not bool:
            raise ValueError("insecure localhost mode must be explicitly boolean")
        if (
            parsed.scheme not in {"http", "https"}
            or not host
            or parsed.username is not None
            or parsed.password is not None
            or parsed.path
            or parsed.query
            or parsed.fragment
            or not self.origin.isascii()
        ):
            raise ValueError("TASTELOOP_ORIGIN must be a canonical HTTP(S) origin")
        if (
            ":" not in host
            and re.fullmatch(
                r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)*"
                r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?",
                host,
            )
            is None
        ):
            raise ValueError("invalid origin host")
        authority = f"[{host}]" if ":" in host else host
        if port is not None:
            if port == 0:
                raise ValueError("invalid origin port")
            if port == (443 if parsed.scheme == "https" else 80):
                raise ValueError("omit the default port from TASTELOOP_ORIGIN")
            authority += f":{port}"
        if self.origin != f"{parsed.scheme}://{authority}":
            raise ValueError("TASTELOOP_ORIGIN must use canonical scheme, host and port")
        if parsed.scheme == "http" and (
            not self.allow_insecure_localhost or host not in {"localhost", "127.0.0.1", "::1"}
        ):
            raise ValueError("HTTP requires explicit insecure localhost development mode")
        if type(self.csrf_secret) is not bytes or len(self.csrf_secret) != 32:
            raise ValueError("CSRF secret must contain exactly 32 random bytes")
        if re.fullmatch(r"[0-9a-f]{64}", self.snapshot_id) is None:
            raise ValueError("configure a valid catalog snapshot ID")
        for limit in (self.requests_per_minute, self.creations_per_minute):
            if type(limit) is not int or limit <= 0:
                raise ValueError("rate limits must be positive integers")

    @property
    def secure_cookie(self) -> bool:
        return self.origin.startswith("https://")

    @property
    def cookie_name(self) -> str:
        return "__Host-tasteloop_session" if self.secure_cookie else "tasteloop_session_dev"

    @property
    def authority(self) -> str:
        return urlsplit(self.origin).netloc

    @classmethod
    def from_environment(cls):
        required = ("TASTELOOP_ORIGIN", "TASTELOOP_CATALOG_SNAPSHOT", "TASTELOOP_CSRF_SECRET")
        if any(not os.environ.get(key) for key in required):
            raise ValueError(
                "configure TASTELOOP_ORIGIN, TASTELOOP_CATALOG_SNAPSHOT and TASTELOOP_CSRF_SECRET"
            )
        encoded = os.environ["TASTELOOP_CSRF_SECRET"]
        if re.fullmatch(r"[0-9a-fA-F]{64}", encoded) is None:
            raise ValueError("TASTELOOP_CSRF_SECRET must encode 32 random bytes as 64 hex digits")
        mode = os.environ.get("TASTELOOP_ALLOW_INSECURE_LOCALHOST", "false")
        if mode not in {"true", "false"}:
            raise ValueError("TASTELOOP_ALLOW_INSECURE_LOCALHOST must be true or false")
        return cls(
            origin=os.environ["TASTELOOP_ORIGIN"],
            snapshot_id=os.environ["TASTELOOP_CATALOG_SNAPSHOT"],
            csrf_secret=bytes.fromhex(encoded),
            allow_insecure_localhost=mode == "true",
        )


class RateLimits:
    """Fixed 60-second windows, bounded memory, one process; no raw tokens stored."""

    def __init__(self):
        self._buckets = {}
        self._lock = threading.Lock()

    def allow(self, key: str, limit: int) -> bool:
        now = time.monotonic()
        with self._lock:
            for stale in [k for k, (start, _) in self._buckets.items() if now - start >= 60]:
                del self._buckets[stale]
            if key not in self._buckets:
                if len(self._buckets) >= 4096:
                    return False
                self._buckets[key] = (now, 0)
            start, count = self._buckets[key]
            if count >= limit:
                return False
            self._buckets[key] = (start, count + 1)
            return True
