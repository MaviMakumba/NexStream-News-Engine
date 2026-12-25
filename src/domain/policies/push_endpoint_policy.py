"""Hangi web push adreslerine istek atılabilir?

Endpoint'i istemci gönderir; sınırsız kabul edilirse worker iç ağdaki servislere
istek atmaya zorlanabilir (SSRF). Tarayıcıların push servisleri az ve bellidir.
"""
import re
from urllib.parse import urlsplit

_PUSH_HOSTS = ("fcm.googleapis.com", "updates.push.services.mozilla.com", "web.push.apple.com")
_PUSH_HOST_SUFFIXES = (".push.services.mozilla.com", ".notify.windows.com", ".push.apple.com")
# Yalnız düz DNS adı: "\\" gibi karakterleri urlsplit ile HTTP istemcisi farklı yorumlar.
_DNS_NAME = re.compile(r"[a-z0-9-]+(\.[a-z0-9-]+)+")


def is_allowed_push_endpoint(url: str) -> bool:
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError:
        return False
    host = (parts.hostname or "").lower()
    return (
        parts.scheme == "https" and port in (None, 443) and "@" not in parts.netloc
        and _DNS_NAME.fullmatch(host) is not None
        and (host in _PUSH_HOSTS or host.endswith(_PUSH_HOST_SUFFIXES))
    )
