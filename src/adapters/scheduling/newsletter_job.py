"""Günlük newsletter job'ı — her gün NEWSLETTER_HOUR_UTC'de digest gönderir.

main.py lifespan'inde background task olarak çalışır; gönderim saatinde aktif 'daily'/'instant' abonelere kişiselleştirilmiş
bir digest yollar: `domain/services/subscriber_matching.py` ile abonenin
tercih ettiği konu/kaynak/keyword'e uyan haberler öne çıkarılır. Hiç tercih
belirtmemiş (veya tercihine uyan haber bulunamayan) abone genel top-10'u alır
— boş mail atmak yerine her zaman bir digest gönderilir.
"""

import asyncio
import logging
from datetime import datetime, timezone, timedelta
from typing import List
from src.infrastructure.config.database import SessionLocal
from src.infrastructure.config.settings import settings
from src.adapters.repositories.job_run_repository import claim_daily_run
from src.adapters.repositories.news_repository import NewsRepository
from src.adapters.repositories.subscriber_repository import SubscriberRepository
from src.adapters.notifications.email_adapter import get_email_adapter
from src.adapters.api.routers.admin_router import get_active_sponsor
from src.domain.models.article import Article
from src.domain.models.subscriber import Subscriber
from src.domain.services.subscriber_matching import has_preferences, article_matches_subscriber

logger = logging.getLogger(__name__)

# Kişiselleştirme için filtrelenecek aday havuzu — nihai digest'ten (10) büyük
# tutulur ki dar tercihli aboneler için de eşleşen haber bulma şansı olsun.
_CANDIDATE_POOL_SIZE = 60
_DIGEST_SIZE = 10

_JOB_NAME = "daily_digest"
# Gönderim saatinde API kapalıysa (deploy, çökme) bu süre içinde açılınca yine gönderilir.
_CATCH_UP = timedelta(hours=6)
_RETRY_SECONDS = 600


def _personalize(pool: List[Article], sub: Subscriber, limit: int = _DIGEST_SIZE) -> List[Article]:
    """Abonenin tercihine uyan haberleri döner; tercih yoksa veya hiç eşleşme
    yoksa genel (filtresiz) listeye düşer — abone her zaman bir şeyler alır."""
    if not has_preferences(sub):
        return pool[:limit]
    matched = [a for a in pool if article_matches_subscriber(a, sub)]
    return matched[:limit] if matched else pool[:limit]


def _next_step(now: datetime) -> tuple[bool, float]:
    """(şimdi gönderilsin mi, sonraki hedefe kaç saniye var). Tekrarı `claim_daily_run` engeller."""
    target = now.replace(hour=settings.newsletter_hour_utc, minute=0, second=0, microsecond=0)
    due = target <= now < target + _CATCH_UP
    following = target if now < target else target + timedelta(days=1)
    return due, (following - now).total_seconds()


async def run_newsletter_job() -> None:
    """Background task: sends daily digest at settings.newsletter_hour_utc every day."""
    email_adapter = get_email_adapter()
    logger.info("Newsletter job başladı (her gün %02d:00 UTC'de)", settings.newsletter_hour_utc)

    while True:
        due, wait = _next_step(datetime.now(timezone.utc))
        if due:
            try:
                await _send_digests(email_adapter)
            except Exception as e:
                logger.error("Newsletter job hatası, %d sn sonra yeniden denenecek: %s", _RETRY_SECONDS, e)
                wait = _RETRY_SECONDS
        logger.info("Newsletter: sonraki kontrol %.0f sn sonra", wait)
        await asyncio.sleep(wait)


async def _send_digests(email_adapter) -> None:
    """Senkron DB/SMTP işi thread'de koşar; gönderim sürerken API donmasın."""
    await asyncio.to_thread(_send_digests_sync, email_adapter)


def _send_digests_sync(email_adapter) -> None:
    db = SessionLocal()
    try:
        candidate_pool = NewsRepository(db).get_latest_news(_CANDIDATE_POOL_SIZE)
        if not candidate_pool:
            logger.info("Newsletter: gönderilecek haber yok, atlanıyor.")
            return
        # Prod'da iki API süreci aynı saate uyanır; günü yalnız biri alabilir. Gönderimden ÖNCE
        # alınır: yarıda çökerse kalan aboneler o gün mail almaz ama kimse iki kez almaz.
        if not claim_daily_run(db, _JOB_NAME, datetime.now(timezone.utc).date()):
            logger.info("Newsletter: bugünün bülteni zaten gönderildi, atlanıyor.")
            return

        sponsor = None
        try:
            sponsor = get_active_sponsor(db)
        except Exception as e:
            logger.warning("Sponsor okunamadı, bülten sponsorsuz gidiyor: %s", e)

        subscribers = SubscriberRepository(db).get_active_subscribers()
        sent = 0
        for sub in subscribers:
            if sub.frequency not in ("daily", "instant"):
                continue
            try:
                articles = _personalize(candidate_pool, sub)
                if email_adapter.send_digest(sub.email, articles, sub.language, sponsor=sponsor):
                    sent += 1
            except Exception as e:
                logger.warning("Digest gönderilemedi (%s): %s", sub.email, e)

        logger.info("Newsletter digest gönderildi: %d/%d abone | sponsor=%s", sent, len(subscribers), sponsor.name if sponsor else None)
    finally:
        db.close()
