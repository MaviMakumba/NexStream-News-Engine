"""Worker süreci — pipeline'ın tüketici ucu (ayrı container'da çalışır).

İki bağımsız döngü: (1) alım: Kafka 'news_updates' mesajı → kaynağın scraper'ı →
kayıt+index; (2) analiz: bekleyen haberleri toplu LLM isteğiyle tamamla.
İlk açılışta tüm kaynaklar bir kez taranır (startup scrape); Kafka kopması
sonsuz döngüde yeniden bağlanılarak tolere edilir.
"""

import asyncio
import json
import logging
import time
from collections import Counter
from contextlib import contextmanager
from typing import Optional
from aiokafka import AIOKafkaConsumer
from src.adapters.scrapers.source_policy import effective_daily_cap, parse_cap_overrides
from src.infrastructure.config.database import SessionLocal
from src.infrastructure.config.settings import settings
from src.infrastructure.logging.logger import setup_logging
from src.infrastructure.observability.sentry import init_sentry
from src.adapters.api.metrics import analysis_pending
from src.adapters.repositories.news_repository import NewsRepository
from src.adapters.repositories.subscriber_repository import SubscriberRepository
from src.adapters.repositories.push_subscription_repository import PushSubscriptionRepository
from src.adapters.notifications.web_push_factory import build_web_push
from src.adapters.analysis.factory import build_analyzer
from src.adapters.scrapers.registry import SCRAPER_REGISTRY
from src.adapters.search.chroma_search_repository import ChromaSearchRepository
from src.adapters.notifications.email_adapter import get_email_adapter, EmailPort
from src.application.services.news_service import NewsService
from src.domain.ports.analysis_port import AnalysisPort

logger = logging.getLogger(__name__)

_search_repo: Optional[ChromaSearchRepository] = None
_email_adapter: Optional[EmailPort] = None
_analyzer: Optional[AnalysisPort] = None


def _get_search_repo() -> Optional[ChromaSearchRepository]:
    global _search_repo
    if _search_repo is None:
        try:
            _search_repo = ChromaSearchRepository()
        except Exception as e:
            logger.warning("ChromaDB bağlantısı kurulamadı, arama/dedup devre dışı: %s", e)
    return _search_repo


def _get_email_adapter() -> EmailPort:
    global _email_adapter
    if _email_adapter is None:
        _email_adapter = get_email_adapter()
    return _email_adapter


def _get_analyzer() -> AnalysisPort:
    """Süreç boyunca TEK analyzer: taşma bütçeleri nesnenin içinde sayılır, her
    haber turunda yeniden kurulursa sayaç sıfırlanır ve sınır hiç işlemez."""
    global _analyzer
    if _analyzer is None:
        _analyzer = build_analyzer()
    return _analyzer


def _daily_cap_for(scraper) -> Optional[int]:
    """Kaynağın günlük tavanı: SOURCE_DAILY_CAPS override > scraper.daily_cap > None (sınırsız)."""
    overrides = parse_cap_overrides(settings.source_daily_caps)
    return effective_daily_cap(scraper.source_name, getattr(scraper, "daily_cap", None), overrides)


@contextmanager
def _news_service():
    """Kendi DB oturumuyla NewsService — alım ve analiz döngüleri oturum paylaşmaz."""
    db = SessionLocal()
    try:
        yield NewsService(
            repository=NewsRepository(db),
            analyzer=_get_analyzer(),
            search_repository=_get_search_repo(),
            subscriber_repository=SubscriberRepository(db),
            email_port=_get_email_adapter(),
            push_repository=PushSubscriptionRepository(db),
            web_push=build_web_push(),
        )
    finally:
        db.close()


async def _process(scraper):
    # Kaynak başına alım sınırı: tek yoğun kaynak turu tekeline almasın.
    cap = settings.worker_max_new_articles_per_run or None
    with _news_service() as service:
        await service.update_news_from_source(scraper, max_new_articles=cap, daily_cap=_daily_cap_for(scraper))


def _pending_count() -> int:
    db = SessionLocal()
    try:
        pending = NewsRepository(db).count_unanalyzed()
        analysis_pending.set(pending)
        return pending
    finally:
        db.close()


def _analyze_batch(failures: Counter) -> int:
    with _news_service() as service:
        return service.analyze_pending(settings.analysis_batch_size, failures)


_PENDING_POLL_SECONDS = 30


async def analysis_loop():
    """Alımdan BAĞIMSIZ analiz döngüsü: dolu parti varken art arda, yoksa seyrek çalışır.

    Groq kotası dolunca yalnız bu döngü (executor thread'inde) bekler; haber alımı
    ve Kafka tüketimi devam eder."""
    failures: Counter = Counter()
    loop = asyncio.get_running_loop()
    while True:
        try:
            await loop.run_in_executor(None, _analyze_batch, failures)
        except Exception as e:
            logger.error("Analiz döngüsü hatası: %s", e)
        await _wait_for_batch(loop)


async def _wait_for_batch(loop) -> None:
    """Tam parti birikene ya da azami bekleme dolana dek bekler.

    Tek uzun uyku kullanılmaz: başta 2 haberlik partiden sonra uyuyan döngü, arkasından
    gelen 370 haberi 18 dakika görmemişti (24 Ara 2026)."""
    waited = settings.groq_request_interval_seconds
    await asyncio.sleep(waited)
    while waited < settings.analysis_max_wait_seconds:
        try:
            if await loop.run_in_executor(None, _pending_count) >= settings.analysis_batch_size:
                return
        except Exception as e:
            logger.error("Bekleyen analiz sayılamadı: %s", e)
        await asyncio.sleep(_PENDING_POLL_SECONDS)
        waited += _PENDING_POLL_SECONDS


def _is_stale_command(timestamp_ms: Optional[int], now: Optional[float] = None) -> bool:
    """Scrape emri settings.worker_stale_command_seconds'tan eski mi?

    Timestamp'i olmayan (None / -1) mesajlar asla bayat sayılmaz — atlamak
    yerine işlemek daha güvenli.
    """
    max_age = settings.worker_stale_command_seconds
    if not max_age or timestamp_ms is None or timestamp_ms < 0:
        return False
    now = time.time() if now is None else now
    return now - timestamp_ms / 1000 > max_age


def _build_consumer() -> AIOKafkaConsumer:
    return AIOKafkaConsumer(
        'news_updates',
        bootstrap_servers=settings.kafka_bootstrap_servers,
        group_id="news_workers_group",
        auto_offset_reset="earliest",
        # Tek bir kaynak Groq rate-limit beklemeleriyle 10+ dk sürebiliyor;
        # varsayılan 5 dk'lık poll aralığı worker'ı her mesajda gruptan
        # attırıyordu (28 Eyl 2026, rpk: STATE Empty / MEMBERS 0).
        max_poll_interval_ms=60 * 60 * 1000,
    )


async def consume():
    setup_logging()
    init_sentry("worker")
    analysis_task = asyncio.create_task(analysis_loop())  # referans tutulmazsa GC görevi düşürebilir
    startup_done = False  # Run startup scrape only once per process, not on every reconnect

    while True:  # outer loop: reconnect on Kafka failures
        consumer = _build_consumer()
        while True:
            try:
                await consumer.start()
                logger.info("Kafka bağlantısı başarılı.")
                break
            except Exception as e:
                logger.warning("Kafka hazır değil, 5sn sonra tekrar: %s", e)
                await asyncio.sleep(5)

        if not startup_done:
            logger.info("Startup scrape başlatılıyor...")
            for scraper in SCRAPER_REGISTRY.values():
                try:
                    await _process(scraper)
                except Exception as e:
                    logger.error("Startup scrape hatası (%s): %s", getattr(scraper, 'source_name', '?'), e)
            logger.info("Startup scrape tamamlandı.")
            startup_done = True

        try:
            skipped = 0
            async for msg in consumer:
                if _is_stale_command(msg.timestamp):
                    skipped += 1
                    if skipped % 500 == 0:
                        logger.info("Bayat scrape emri atlandı (toplam %d)", skipped)
                    continue
                if skipped:
                    logger.info("%d bayat scrape emri atlandı", skipped)
                    skipped = 0
                data = json.loads(msg.value)
                source = data.get("source")
                scraper = SCRAPER_REGISTRY.get(source)
                if not scraper:
                    logger.warning("Bilinmeyen kaynak: %s", source)
                    continue
                logger.info("İşleniyor: %s", source)
                try:
                    await _process(scraper)
                except Exception as e:
                    logger.error("Mesaj işleme hatası (%s), sonraki mesaja geçiliyor: %s", source, e)
        except Exception as e:
            logger.error("Kafka consumer bağlantı hatası, 10sn sonra yeniden bağlanılıyor: %s", e)
            await asyncio.sleep(10)
        finally:
            try:
                await consumer.stop()
            except Exception:
                pass


if __name__ == "__main__":
    # v2.1.1 (18 Ağu 2026): worker'ın kendi HTTP sunucusu yoktu (kafka_consumer
    # ASGI değil, düz bir Python script) — `articles_processed_total` gibi asıl
    # pipeline sayaçları BURADA artıyor ama Prometheus SADECE app:8000/metrics'i
    # tarıyordu, worker'ın sayaçlarına HİÇ erişemiyordu. Bu, bugün eklenen
    # "1 saattir yeni haber işlenmedi" alert kuralının ilk kez tetiklenmesiyle
    # (yanlış pozitif — DatasourceNoData) bulundu: metrik prod'da HİÇ VERİ
    # ÜRETMEMİŞ, muhtemelen v1.6'dan beri. prometheus_client'ın kendi hafif
    # HTTP sunucusu (uvicorn/FastAPI gerekmez) 9100'de açılıyor; prometheus.yml
    # yeni bir scrape job'u ile tarıyor.
    from prometheus_client import start_http_server
    start_http_server(9100)
    asyncio.run(consume())
