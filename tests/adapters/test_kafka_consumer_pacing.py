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


def _run_loop(outcomes, pending):
    """Döngüyü `outcomes` bitene dek koşar; (partiler arası beklemeler, _analyze_batch mock'u) döner."""
    waits, current = [], []

    async def fake_sleep(seconds):
        current.append(seconds)

    def batch(failures):
        if current:
            waits.append(sum(current))
            current.clear()
        if not outcomes:
            raise _Stop
        result = outcomes.pop(0)
        if isinstance(result, Exception):
            raise result
        return result

    with patch.object(kafka_consumer, "_analyze_batch", side_effect=batch) as mock, \
         patch.object(kafka_consumer, "_pending_count", side_effect=pending), \
         patch.object(kafka_consumer.asyncio, "sleep", fake_sleep):
        with pytest.raises(_Stop):
            asyncio.run(kafka_consumer.analysis_loop())
    return waits, mock


def test_full_backlog_is_worked_through_without_long_waits():
    waits, _ = _run_loop([2, 8, 8], pending=lambda: 370)
    assert waits == [settings.groq_request_interval_seconds] * 3


def test_loop_wakes_up_when_a_batch_fills_while_waiting():
    counts = iter([0, 3, 8])
    waits, _ = _run_loop([0], pending=lambda: next(counts))
    assert waits == [settings.groq_request_interval_seconds + 2 * kafka_consumer._PENDING_POLL_SECONDS]


def test_partial_batch_waits_the_full_window():
    waits, _ = _run_loop([0], pending=lambda: 3)
    assert settings.analysis_max_wait_seconds <= waits[0] <= settings.analysis_max_wait_seconds + kafka_consumer._PENDING_POLL_SECONDS


def test_analysis_loop_survives_errors_and_keeps_failure_counts():
    def broken():
        raise RuntimeError("db")
    waits, batch = _run_loop([RuntimeError("db"), 0], pending=broken)
    assert len(waits) == 2
    first, second = (c.args[0] for c in batch.call_args_list[:2])
    assert isinstance(first, Counter) and first is second


def test_worst_day_fits_the_free_quota():
    """Tavan 950 haber/gün (test_source_portfolio.py), 2 birincil model x 100 istek.
    En kötü durum: her beklemede 1 haberlik kısmi parti, kalan haberler dolu partilerde."""
    partial = 86400 // settings.analysis_max_wait_seconds
    full = -(-(950 - partial) // settings.analysis_batch_size)
    assert partial + full <= 200
