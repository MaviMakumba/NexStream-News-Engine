"""TLS sertifika süresi izleme — nginx'in GERÇEKTEN sunduğu sertifikayı ölçer.

16 Ara 2026 dersi: certbot sertifikayı 11 Kasım'da diskte doğru yeniledi ama
nginx 25 Ekim'den beri reload görmediği için hafızadaki eski sertifikayı
sunmaya devam etti; 11 Aralık'ta süresi doldu, Cloudflare 526 verdi ve site
~5 gün kimse fark etmeden kapalı kaldı. Diskteki dosyaya bakan bir kontrol bunu
YAKALAMAZDI (dosya doğruydu) — bu yüzden nginx'e TLS el sıkışmasıyla bağlanıp
sunulan sertifikanın kendisini okuyoruz.

Sonuç `nexstream_tls_cert_days_remaining` gauge'una yazılır; Grafana alert'i
(`infra/grafana/provisioning/alerting/rules.yml`) 14 günün altında uyarır.
Doğrulanamayan (süresi dolmuş/yanlış isimli) sertifika -1 olarak raporlanır.
Bağlantı hatası (nginx kapalı) değeri DEĞİŞTİRMEZ, sadece sayaç artar — "ağ
sorunu" ile "sertifika geçersiz"i karıştırmamak için.

main.py lifespan'inde background task olarak çalışır; prod'da `--workers 2`
yüzünden iki kopya koşar — salt okunur ve idempotent olduğu için zararsız
(her process kendi /metrics'ini doldurur).
"""

import asyncio
import logging
import socket
import ssl
import time
from urllib.parse import urlparse

import certifi

from src.adapters.api.metrics import tls_cert_days_remaining, tls_probe_failures_total
from src.infrastructure.config.settings import settings

logger = logging.getLogger(__name__)

INVALID_CERT_DAYS = -1.0
_SECONDS_PER_DAY = 86400.0


def probe_cert_days_remaining(
    host: str, port: int, server_name: str, timeout: float, cafile: str | None = None,
) -> float:
    """`host:port`'a `server_name` SNI'siyle bağlanıp sunulan sertifikanın kalan gününü döner.

    Sertifika doğrulanamazsa (süresi dolmuş, isim uyuşmuyor, zincir eksik)
    INVALID_CERT_DAYS döner. Bağlantı hatası (OSError) çağırana fırlatılır.
    `cafile` varsayılanı certifi'nin genel CA paketi (Let's Encrypt dahil).
    """
    context = ssl.create_default_context(cafile=cafile or certifi.where())
    try:
        with socket.create_connection((host, port), timeout=timeout) as sock:
            with context.wrap_socket(sock, server_hostname=server_name) as tls:
                cert = tls.getpeercert()
    except ssl.SSLCertVerificationError as e:
        logger.error("TLS sertifikası doğrulanamadı (%s:%d, SNI=%s): %s", host, port, server_name, e)
        return INVALID_CERT_DAYS

    not_after = ssl.cert_time_to_seconds(cert["notAfter"])
    return (not_after - time.time()) / _SECONDS_PER_DAY


def _server_name() -> str:
    return urlparse(settings.frontend_url).hostname or ""


async def run_tls_expiry_job() -> None:
    """Background task: tls_probe_interval_seconds'ta bir sunulan sertifikayı ölçer."""
    host = settings.tls_probe_host
    server_name = _server_name()
    if not host or not server_name:
        logger.info("TLS sertifika izleme kapalı (TLS_PROBE_HOST veya FRONTEND_URL boş)")
        return

    logger.info(
        "TLS sertifika izleme başladı (%s:%d, SNI=%s, her %d sn)",
        host, settings.tls_probe_port, server_name, settings.tls_probe_interval_seconds,
    )
    while True:
        try:
            days = await asyncio.to_thread(
                probe_cert_days_remaining,
                host, settings.tls_probe_port, server_name, settings.tls_probe_timeout_seconds,
            )
            tls_cert_days_remaining.set(days)
            logger.info("TLS sertifikası: %.1f gün kaldı", days)
            wait = settings.tls_probe_interval_seconds
        except asyncio.CancelledError:
            break
        except Exception as e:
            # Compose'da nginx app'e bağımlı → app açılışında nginx henüz yok.
            # Kısa aralıkla yeniden dene, yoksa gauge saatlerce boş kalır.
            tls_probe_failures_total.inc()
            logger.warning("TLS sertifika ölçümü başarısız (%s:%d): %s", host, settings.tls_probe_port, e)
            wait = settings.tls_probe_retry_seconds

        try:
            await asyncio.sleep(wait)
        except asyncio.CancelledError:
            break
