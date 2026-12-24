"""Alıcı başına mail sınırı.

Uç limitleri IP başınadır; birçok IP'den aynı kutu mail yağmuruna tutulabilirdi. Sayaç adrese
bağlıdır (hesap silinip yeniden açılınca sıfırlanmaz) ve limiter deposunda atomik artar: prod'da
Redis, iki worker ortak kullanır.
"""

import hashlib
import logging

from limits import parse

from src.adapters.api.limiter import limiter

logger = logging.getLogger(__name__)

_LIMIT = parse("4/hour")


def reserve_mail(kind: str, email: str) -> bool:
    """Bu adrese `kind` türünde bir mail daha gönderilebilir mi; gönderilebilirse hakkı düşer."""
    recipient = hashlib.sha256(email.strip().lower().encode()).hexdigest()
    try:
        return limiter.limiter.hit(_LIMIT, "mail", kind, recipient)
    except Exception as e:  # depo erişilemezse mail akışı durmasın; IP limiti hâlâ geçerli
        logger.warning("Mail sınırı denetlenemedi: %s", e)
        return True
