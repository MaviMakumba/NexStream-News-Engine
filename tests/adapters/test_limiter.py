"""Limiter sayacı Redis'te tutulur: prod'da 2 worker var, in-memory sayaç limiti
fiilen ikiye katlar."""

from src.adapters.api.limiter import _limiter_storage_uri


def test_limiter_storage_uri_uses_redis_when_configured():
    assert _limiter_storage_uri("redis://redis:6379/0") == "redis://redis:6379/0"


def test_limiter_storage_uri_falls_back_to_in_memory_when_redis_url_empty():
    """REDIS_URL boşsa (dev/tek-worker) None döner — slowapi bunu in-memory'e
    yorumlar, mevcut dev davranışı bozulmaz."""
    assert _limiter_storage_uri("") is None
