"""slowapi rate limiter singleton'ı — tüm router'lar bu instance'ı paylaşır.

Sayaç Redis'te tutulur: prod 2 uvicorn worker ile koşar, in-memory sayaç limiti fiilen
ikiye katlardı. `redis_url` boşsa (dev) in-memory'e düşer.
`in_memory_fallback_enabled=True`: Redis erişilemezse istekler 500 ile çökmez.
"""

import ipaddress
from typing import Optional

from fastapi import Request
from slowapi import Limiter
from src.adapters.api.request_context import client_ip

from src.infrastructure.config.settings import settings


def _limiter_storage_uri(redis_url: str) -> Optional[str]:
    """REDIS_URL doluysa onu, boşsa None (slowapi'nin in-memory varsayılanı) döner."""
    return redis_url or None


# slowapi'nin get_remote_address'i KULLANILMAZ: request.client.host prod'da nginx'in
# iç IP'sidir, tüm ziyaretçiler tek kovada sayılırdı. client_ip gerçek adresi okur.
def rate_limit_key(request: Request) -> str:
    """IPv4'te adres, IPv6'da /64 ağı: tek ev bağlantısı 2^64 adres kullanabildiği için adres başına sayaç işlemez."""
    ip = client_ip(request)
    try:
        address = ipaddress.ip_address(ip)
    except ValueError:
        return ip
    if address.version == 6 and address.ipv4_mapped is None:
        return str(ipaddress.ip_network((address, 64), strict=False))
    return ip


limiter = Limiter(
    key_func=rate_limit_key,
    storage_uri=_limiter_storage_uri(settings.redis_url),
    in_memory_fallback_enabled=True,
)
