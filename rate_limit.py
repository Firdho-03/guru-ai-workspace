"""Pembatas laju permintaan (rate limiter) sederhana di memori, tanpa dependensi tambahan.

Dipakai untuk melindungi endpoint sensitif: login, registrasi, unggah modul,
generate, dan uji koneksi provider. Kunci default adalah alamat IP klien.
"""
import os
import threading
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request


class SlidingWindowRateLimiter:
    """Rate limiter jendela geser per kunci. Aman terhadap thread."""

    def __init__(self):
        self._hits: dict = defaultdict(deque)
        self._lock = threading.Lock()

    def allow(self, key: str, limit: int, window_seconds: int) -> bool:
        now = time.monotonic()
        with self._lock:
            dq = self._hits[key]
            while dq and now - dq[0] > window_seconds:
                dq.popleft()
            if len(dq) >= limit:
                return False
            dq.append(now)
            return True

    def reset(self):
        with self._lock:
            self._hits.clear()


_LIMITER = SlidingWindowRateLimiter()


def reset():
    """Kosongkan semua catatan hit (dipakai oleh test)."""
    _LIMITER.reset()


def _client_ip(request: Request) -> str:
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


def enforce(request: Request, scope: str, limit: int, window_seconds: int = 60):
    """Tolak permintaan dengan HTTP 429 jika batas laju terlampaui."""
    if os.getenv("RATE_LIMIT_ENABLED", "true").strip().lower() in ("false", "0", "no", "off"):
        return

    key = f"{scope}:{_client_ip(request)}"
    if not _LIMITER.allow(key, limit, window_seconds):
        raise HTTPException(
            status_code=429,
            detail="Terlalu banyak permintaan. Silakan coba lagi beberapa saat.",
            headers={"Retry-After": str(window_seconds)},
        )
