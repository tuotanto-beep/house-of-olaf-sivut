"""HTTP-kerros: async httpx, levyvälimuisti, host-kohtainen rate limit ja eksponentiaalinen backoff.

Rajat (dokumentaatiosta, käytämme selvästi pienempiä):
- Polymarket Gamma /events 500 req / 10 s, CLOB /books 500 req / 10 s (Cloudflare-throttlaus)
- Kalshi: token bucket, julkisille pyynnöille omat rajat; 429 -> backoff (ei Retry-After-otsaketta)
- The Odds API: krediittikiintiö; vastaukset välimuistiin, jotta toistoajo ei kuluta krediittejä
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import random
import time
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import httpx

log = logging.getLogger(__name__)

# pyyntöä sekunnissa per host (konservatiivinen)
HOST_RATES = {
    "gamma-api.polymarket.com": 10.0,
    "clob.polymarket.com": 10.0,
    "data-api.polymarket.com": 5.0,
    "api.elections.kalshi.com": 5.0,
    "api.the-odds-api.com": 2.0,
}
RETRY_STATUS = {429, 500, 502, 503, 504}


class RateLimiter:
    def __init__(self, rate: float):
        self.interval = 1.0 / rate
        self._next = 0.0
        self._lock = asyncio.Lock()

    async def wait(self) -> None:
        async with self._lock:
            now = time.monotonic()
            if self._next > now:
                await asyncio.sleep(self._next - now)
                now = time.monotonic()
            self._next = now + self.interval


class HttpError(RuntimeError):
    def __init__(self, status: int, url: str, body: str = ""):
        super().__init__(f"HTTP {status} {url} {body[:200]}")
        self.status = status


class Http:
    def __init__(self, cache_dir: Path, max_retries: int = 5, timeout: float = 30.0):
        self.cache_dir = cache_dir
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.max_retries = max_retries
        self.client = httpx.AsyncClient(
            timeout=timeout,
            headers={"User-Agent": "sports-scanner/1.0 (read-only)", "Accept-Encoding": "gzip"},
            follow_redirects=True,
        )
        self.limiters: dict[str, RateLimiter] = {}
        self.last_headers: dict[str, httpx.Headers] = {}

    async def close(self) -> None:
        await self.client.aclose()

    async def __aenter__(self) -> "Http":
        return self

    async def __aexit__(self, *exc) -> None:
        await self.close()

    def _limiter(self, url: str) -> RateLimiter:
        host = urlsplit(url).hostname or ""
        if host not in self.limiters:
            self.limiters[host] = RateLimiter(HOST_RATES.get(host, 2.0))
        return self.limiters[host]

    def _cache_path(self, method: str, url: str, params: Any, body: Any) -> Path:
        key = json.dumps([method, url, params, body], sort_keys=True, default=str)
        return self.cache_dir / (hashlib.sha256(key.encode()).hexdigest() + ".json")

    async def request_json(
        self,
        method: str,
        url: str,
        *,
        params: Any = None,
        json_body: Any = None,
        headers: dict[str, str] | None = None,
        ttl: float = 0,
    ) -> Any:
        """Palauttaa JSON-vastauksen. `ttl` > 0 käyttää levyvälimuistia.

        Otsakkeet (esim. API-avain) eivät ole osa välimuistiavainta, eivätkä ne tallennu levylle.
        """
        cpath = self._cache_path(method, url, params, json_body)
        if ttl > 0 and cpath.exists():
            try:
                cached = json.loads(cpath.read_text())
                if time.time() - cached["ts"] < ttl:
                    return cached["data"]
            except (ValueError, KeyError):
                pass

        delay = 1.0
        for attempt in range(self.max_retries + 1):
            await self._limiter(url).wait()
            try:
                resp = await self.client.request(method, url, params=params, json=json_body, headers=headers)
            except (httpx.TransportError, httpx.TimeoutException) as e:
                if attempt == self.max_retries:
                    raise
                log.warning("Verkkovirhe %s (%s), uusi yritys %.1fs päästä", url, e, delay)
                await asyncio.sleep(delay + random.random() * 0.5)
                delay = min(delay * 2, 30)
                continue
            if resp.status_code in RETRY_STATUS and attempt < self.max_retries:
                ra = resp.headers.get("Retry-After")
                wait = float(ra) if ra and ra.replace(".", "").isdigit() else delay
                log.warning("HTTP %s %s, odotetaan %.1fs", resp.status_code, url, wait)
                await asyncio.sleep(wait + random.random() * 0.5)
                delay = min(delay * 2, 30)
                continue
            if resp.status_code >= 400:
                raise HttpError(resp.status_code, url, resp.text)
            self.last_headers[urlsplit(url).hostname or ""] = resp.headers
            data = resp.json()
            if ttl > 0:
                cpath.write_text(json.dumps({"ts": time.time(), "data": data}))
            return data
        raise RuntimeError("unreachable")

    async def get(self, url: str, params: Any = None, ttl: float = 0, headers: dict | None = None) -> Any:
        return await self.request_json("GET", url, params=params, ttl=ttl, headers=headers)

    async def post(self, url: str, body: Any, ttl: float = 0) -> Any:
        return await self.request_json("POST", url, json_body=body, ttl=ttl)
