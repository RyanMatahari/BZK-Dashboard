"""Bounded HTTP GET transport with retries, provenance cache and failure records."""
from __future__ import annotations

import hashlib
import json
import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import httpx

from .models import Failure
from .storage import atomic_write, immutable_write


class SourceError(RuntimeError):
    def __init__(self, failure: Failure):
        super().__init__(f"{failure.stage}: {failure.code}: {failure.detail}")
        self.failure = failure


class PolicyBlocked(RuntimeError):
    """No request made because current access policy is unresolved."""


class Fetcher:
    def __init__(self, cache_dir: Path, *, offline: bool = False,
                 transport: httpx.BaseTransport | None = None, interval: float = 1.0,
                 sleep=time.sleep, refresh: bool = False):
        if offline and refresh:
            raise ValueError("offline and refresh are mutually exclusive")
        self.cache_dir = cache_dir
        self.offline = offline
        self.refresh = refresh
        self.interval = interval
        self.sleep = sleep
        self.last_request = 0.0
        self.events: list[dict[str, Any]] = []
        self.client = httpx.Client(timeout=httpx.Timeout(25.0), follow_redirects=False,
                                   transport=transport,
                                   headers={"User-Agent": "BZK-EPA-Research-POC/0.1 (bounded academic API study)",
                                            "Accept": "application/json, application/pdf, application/xml"})

    def close(self) -> None:
        self.client.close()

    def fail(self, url: str, code: str, detail: str, stage: str = "fetch") -> SourceError:
        return SourceError(Failure(source=urlparse(url).netloc, stage=stage, url=url,
                                   code=code, detail=detail, retrieved_at_utc=datetime.now(timezone.utc)))

    def get(self, url: str, params: dict | None = None) -> tuple[bytes, dict]:
        request = self.client.build_request("GET", url, params=params)
        exact = str(request.url)
        key = hashlib.sha256(exact.encode()).hexdigest()
        index = self.cache_dir / "requests" / f"{key}.json"
        if index.exists() and not self.refresh:
            meta = json.loads(index.read_text(encoding="utf-8"))
            body = (self.cache_dir / "blobs" / meta["sha256"]).read_bytes()
            if hashlib.sha256(body).hexdigest() != meta["sha256"]:
                raise self.fail(exact, "CACHE_CORRUPT", "snapshot checksum mismatch")
            self.events.append({**meta, "cached": True})
            return body, meta
        if self.offline:
            raise self.fail(exact, "OFFLINE_CACHE_MISS", "no saved response")
        if request.url.scheme != "https" or request.url.host not in {
            "gegevensmagazijn.tweedekamer.nl", "data.overheid.nl"
        }:
            raise self.fail(exact, "UNAPPROVED_URL", "only documented official HTTPS sources allowed")
        for attempt in range(3):
            self.sleep(max(0, self.interval - (time.monotonic() - self.last_request)))
            now = datetime.now(timezone.utc).isoformat()
            try:
                self.last_request = time.monotonic()
                with self.client.stream("GET", request.url) as response:
                    status = response.status_code
                    self.events.append({"url": exact, "status": status, "retrieved_at_utc": now, "attempt": attempt + 1})
                    if status == 429 or status in (500, 502, 503, 504):
                        if attempt == 2:
                            raise self.fail(exact, f"HTTP_{status}", "retry budget exhausted")
                        retry = response.headers.get("Retry-After", "")
                        try:
                            delay = float(retry)
                        except ValueError:
                            try:
                                delay = (parsedate_to_datetime(retry) - datetime.now(timezone.utc)).total_seconds()
                            except (ValueError, TypeError):
                                delay = 2 ** attempt
                        if delay > 30:
                            raise self.fail(exact, f"HTTP_{status}", "Retry-After exceeds bounded wait; retry later")
                        self.sleep(max(0, delay))
                        continue
                    if status != 200:
                        raise self.fail(exact, f"HTTP_{status}", "HTTP failure; redirects/access denials not followed")
                    body = bytearray()
                    for chunk in response.iter_bytes():
                        body.extend(chunk)
                        if len(body) > 8_000_000:
                            raise self.fail(exact, "SIZE_LIMIT", "response exceeds 8 MB cap")
                    payload = bytes(body)
                    sha = hashlib.sha256(payload).hexdigest()
                    meta = {"url": exact, "status": status, "retrieved_at_utc": now,
                            "content_type": response.headers.get("Content-Type", ""), "sha256": sha}
                    immutable_write(self.cache_dir / "blobs" / sha, payload)
                    if index.exists():
                        previous = index.read_bytes()
                        immutable_write(self.cache_dir / "observations" / key / (hashlib.sha256(previous).hexdigest() + ".json"), previous)
                    encoded = json.dumps(meta, sort_keys=True).encode()
                    immutable_write(self.cache_dir / "observations" / key / (hashlib.sha256(encoded).hexdigest() + ".json"), encoded)
                    atomic_write(index, encoded)
                    return payload, meta
            except (httpx.TimeoutException, httpx.NetworkError, httpx.RemoteProtocolError) as exc:
                self.events.append({"url": exact, "status": None, "error": type(exc).__name__, "retrieved_at_utc": now})
                if attempt == 2:
                    raise self.fail(exact, "TRANSPORT_ERROR", type(exc).__name__) from exc
                self.sleep(2 ** attempt)
        raise AssertionError("unreachable")

    def json(self, url: str, params: dict | None = None) -> tuple[dict, dict]:
        body, meta = self.get(url, params)
        try:
            value = json.loads(body)
            if not isinstance(value, dict):
                raise ValueError("expected JSON object")
            return value, meta
        except (ValueError, UnicodeError) as exc:
            raise self.fail(meta["url"], "PARSE_ERROR", "expected JSON object", "parse") from exc
