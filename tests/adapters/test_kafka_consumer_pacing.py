"""Worker'ın iki döngüsü: haber alımı LLM kotasından bağımsız ilerlemeli.

24 Ara 2026: Groq ücretsiz kotası model başına 100 istek/güne düşünce haber başına
~14 dk bekleniyor, 28 kaynağın turu bitmiyor ve Kafka kuyruğu hiç tüketilmiyordu.
"""
import asyncio
from collections import Counter
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.adapters.messaging import kafka_consumer
from src.infrastructure.config.settings import settings


@pytest.fixture
def service():
    mock_service = MagicMock()
    mock_service.update_news_from_source = AsyncMock()
    names = ("SessionLocal", "NewsRepository", "SubscriberRepository", "PushSubscriptionRepository",
             "_get_analyzer", "build_web_push", "_get_search_repo", "_get_email_adapter")
    patchers = [patch.object(kafka_consumer, n) for n in names]
    patchers.append(patch.object(kafka_consumer, "NewsService", return_value=mock_service))
    for p in patchers:
        p.start()
    yield mock_service
    for p in patchers:
        p.stop()


def test_ingest_never_triggers_analysis(service):
    asyncio.run(kafka_consumer._process(MagicMock(daily_cap=None)))
    service.update_news_from_source.assert_awaited_once()
    service.analyze_pending.assert_not_called()


def test_analyzer_is_built_once_per_process():
    """Taşma bütçesi analyzer nesnesinde sayılır; her turda yeniden kurulursa hiç dolmaz."""
    with patch.object(kafka_consumer, "_analyzer", None), \
         patch.object(kafka_consumer, "build_analyzer") as build:
        assert kafka_consumer._get_analyzer() is kafka_consumer._get_analyzer()
    build.assert_called_once()


class _Stop(BaseException):
    pass


def _sleeps_of_loop(outcomes):
    sleeps = []

    async def fake_sleep(seconds):
        sleeps.append(seconds)
        if len(sleeps) == len(outcomes):
            raise _Stop

    with patch.object(kafka_consumer, "_analyze_batch", side_effect=outcomes) as batch, \
         patch.object(kafka_consumer.asyncio, "sleep", fake_sleep):
        with pytest.raises(_Stop):
            asyncio.run(kafka_consumer.analysis_loop())
    return sleeps, batch


def test_analysis_loop_is_fast_on_full_batches_and_slow_otherwise():
    full = settings.analysis_batch_size
    sleeps, _ = _sleeps_of_loop([full, full - 1, 0])
    fast, slow = settings.groq_request_interval_seconds, settings.analysis_max_wait_seconds
    assert sleeps == [fast, slow, slow]


def test_analysis_loop_survives_errors_and_keeps_failure_counts():
    sleeps, batch = _sleeps_of_loop([RuntimeError("db"), 0])
    assert len(sleeps) == 2
    first, second = (c.args[0] for c in batch.call_args_list)
    assert isinstance(first, Counter) and first is second


def test_worst_day_fits_the_free_quota():
    """Tavan 950 haber/gün (test_source_portfolio.py), 2 birincil model x 100 istek.
    En kötü durum: her beklemede 1 haberlik kısmi parti, kalan haberler dolu partilerde."""
    partial = 86400 // settings.analysis_max_wait_seconds
    full = -(-(950 - partial) // settings.analysis_batch_size)
    assert partial + full <= 200
