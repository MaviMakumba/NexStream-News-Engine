"""Bülten iptal linki imzası — adresi bilen herkes başkasını çıkaramasın diye.

Link adrese bağlı bir HMAC-SHA256 `token` taşır. KASITLI olarak süresiz ve stateless:
aylar önceki bir digest'teki link de çalışmalı (RFC 2369).

Secret: `settings.unsubscribe_token_secret`, boşsa `settings.api_key`. E-posta imza
öncesi lowercase normalize edilir — eski abone kayıtları karışık harfli olabilir.
"""

import hashlib
import hmac
from typing import Optional

from src.adapters.api.auth import constant_time_equals
from src.infrastructure.config.settings import settings


def _secret() -> bytes:
    return (settings.unsubscribe_token_secret or settings.api_key).encode()


def make_unsubscribe_token(email: str) -> str:
    return hmac.new(_secret(), email.strip().lower().encode(), hashlib.sha256).hexdigest()


def verify_unsubscribe_token(email: str, token: Optional[str]) -> bool:
    if not token:
        return False
    return constant_time_equals(make_unsubscribe_token(email), token)
