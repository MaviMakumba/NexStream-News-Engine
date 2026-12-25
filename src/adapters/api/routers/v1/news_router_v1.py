"""Public API v1 (/api/v1) — dış tüketiciler için sürümlü, kotalı haber API'si.

/news router'ından farkları:
    * Sürümlüdür — kırıcı değişiklik v2'ye gider, v1 sözleşmesi korunur
    * Cursor-based pagination (offset yerine id imleci → tutarlı sayfalama)
    * check_tier_limit ile günlük kota: Free 100 / Pro 2000 / Enterprise sınırsız
    * Kullanımı usage_tracking_middleware loglar (kota sayacının kaynağı)

Kimlik: X-Session-Token (web) veya X-User-Key (kişisel API anahtarı, v1.11).
Anonim erişim serbesttir ama kota takibi yapılmaz, sadece IP rate limit uygulanır.
"""

import csv
import io
import json
import time
from datetime import date, datetime, time as dtime, timezone
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import Response
from typing import Optional

from src.domain.schemas.news_schema import (
    NewsPage, NewsResponse, SearchRequest, SearchResult, TrendingResponse,
    RelatedResponse, StoryClusterResponse, AskRequest, RagAnswerResponse,
)
from src.domain.news_cursor import decode_cursor, encode_cursor, legacy_cursor_id
from sqlalchemy.orm import Session
from src.infrastructure.config.database import get_db
from src.adapters.api.security_audit import record_security_event
from src.domain.models.security_event import EventCategory, EventType
from src.domain.models.user import User, UserTier, TIER_SEARCH_RESULT_CAP, tier_at_least
from src.domain.ports.question_answering_port import QuestionAnsweringError
from src.application.services.news_service import NewsService
from src.dependencies import get_news_service
from src.adapters.api.limiter import limiter
from src.adapters.api.metrics import search_latency_seconds
from src.adapters.api.auth_utils import check_tier_limit, user_effective_tier
from src.adapters.scrapers.registry import SCRAPER_REGISTRY
from src.domain.topics import TOPICS
from src.infrastructure.config.settings import settings

router = APIRouter(prefix="/api/v1", tags=["API v1"], dependencies=[Depends(check_tier_limit)])

# Ham veri export'un hem CSV hem JSON çıktısında paylaştığı kolon sırası.
_EXPORT_FIELDS = [
    "id", "title", "source", "url", "published_at", "created_at",
    "topic", "sentiment_label", "sentiment_score", "quality_score",
    "credibility_score", "corroboration_count", "trust_score",
    "trust_breakdown", "is_duplicate", "entities", "summary", "content",
]


def _export_row(article) -> dict:
    """JSON çıktısı için — `entities`/`trust_breakdown` iç içe obje olarak kalır."""
    return NewsResponse.model_validate(article).model_dump(mode="json")


def _csv_safe(value):
    """Excel "=", "+", "-", "@" ile başlayan metni formül sayıp çalıştırır; başlığı kaynak site yazar."""
    if isinstance(value, str) and value.startswith(("=", "+", "-", "@", "\t", "\r")):
        return "'" + value
    return value


def _export_csv_row(article) -> dict:
    """CSV çıktısı için — `entities`/`trust_breakdown` düz bir hücreye sığması
    için JSON string'e çevrilir (nested obje CSV hücresine yazılamaz)."""
    row = _export_row(article)
    row["entities"] = json.dumps(row["entities"], ensure_ascii=False) if row["entities"] else ""
    row["trust_breakdown"] = json.dumps(row["trust_breakdown"], ensure_ascii=False)
    return {key: _csv_safe(value) for key, value in row.items()}


@router.get("/news", response_model=NewsPage)
@limiter.limit("120/minute")
def get_news_v1(
    request: Request,
    limit: int = Query(20, ge=1, le=100, description="Sayfa başına haber sayısı"),
    cursor: Optional[str] = Query(None, max_length=64, description="Önceki yanıttaki next_cursor (opak string; cursor-based pagination)"),
    source: Optional[str] = Query(None, max_length=64),
    sentiment: Optional[str] = Query(None, pattern="^(Positive|Negative|Neutral)$"),
    topic: Optional[str] = Query(None, max_length=32),
    min_quality: Optional[float] = Query(None, ge=0.0, le=1.0, description="Sadece bu kalite skorunun üzerindeki haberler"),
    service: NewsService = Depends(get_news_service),
):
    """Cursor-based sayfalı haber listesi.

    İlk sayfa: cursor gönderme. Sonraki sayfa: önceki yanıttaki next_cursor'ı
    cursor olarak gönder. next_cursor null ise daha fazla haber yok.
    """
    # limit+1 çekilir: fazladan kayıt varsa bir sonraki sayfa var demektir.
    before = None
    if cursor is not None:
        try:
            legacy_id = legacy_cursor_id(cursor)
            before = service.cursor_for_article_id(legacy_id) if legacy_id is not None else decode_cursor(cursor)
        except ValueError:
            before = None
        if before is None:
            raise HTTPException(status_code=400, detail="Geçersiz cursor")
    items = service.list_news_paginated(limit + 1, before, source, sentiment, topic, min_quality)
    next_cursor = encode_cursor(items[limit - 1]) if len(items) > limit else None
    page_items = items[:limit]
    return NewsPage(items=page_items, next_cursor=next_cursor, count=len(page_items))


@router.post("/news/search", response_model=list[SearchResult])
@limiter.limit("30/minute")
def search_news_v1(
    request: Request,
    body: SearchRequest,
    user: Optional[User] = Depends(check_tier_limit),
    service: NewsService = Depends(get_news_service),
):
    """Hybrid arama: ChromaDB semantik + PostgreSQL keyword birleşimi.

    Sonuç sayısı kademeye göre tavanlanır (bkz. TIER_SEARCH_RESULT_CAP) —
    anonim istekler Free tavanını alır.
    """
    cap = TIER_SEARCH_RESULT_CAP[user_effective_tier(user) if user else UserTier.FREE]
    n_results = min(body.n_results, cap)
    start = time.time()
    results = service.hybrid_search(body.query, n_results, body.source, body.sentiment)
    search_latency_seconds.observe(time.time() - start)
    return results


@router.get("/news/trending", response_model=TrendingResponse)
@limiter.limit("30/minute")
def get_trending_v1(
    request: Request,
    hours: int = Query(6, ge=1, le=72),
    limit: int = Query(10, ge=1, le=30),
    service: NewsService = Depends(get_news_service),
):
    """Son N saatin en sık geçen entity'leri (gündem)."""
    return service.get_trending(hours, limit)


@router.get("/news/sources")
def get_sources_v1():
    """Sistemdeki aktif haber kaynaklarının listesi."""
    return list(SCRAPER_REGISTRY.keys())


@router.get("/news/topics")
def get_topics_v1():
    """Geçerli konu kimlikleri + TR/EN etiketleri (`topic=` filtresinin alabileceği değerler)."""
    return [{"id": t.id, "labels": dict(t.labels)} for t in TOPICS]


@router.get("/news/export")
@limiter.limit("10/minute")
def export_news_v1(
    request: Request,
    format: str = Query("csv", pattern="^(csv|json)$"),
    source: Optional[str] = Query(None, max_length=64),
    sentiment: Optional[str] = Query(None, pattern="^(Positive|Negative|Neutral)$"),
    topic: Optional[str] = Query(None, max_length=32),
    min_quality: Optional[float] = Query(None, ge=0.0, le=1.0),
    date_from: Optional[date] = Query(None, description="YYYY-MM-DD, dahil"),
    date_to: Optional[date] = Query(None, description="YYYY-MM-DD, dahil"),
    user: Optional[User] = Depends(check_tier_limit),
    service: NewsService = Depends(get_news_service),
    db: Session = Depends(get_db),
):
    """Ham veri export — Enterprise özelliği. CSV veya JSON, filtre + tarih aralığı destekler.

    Tek istekte `settings.export_max_rows` ile sınırlanır (runaway sorgudan
    korumak için); günlük kota kontrolüne ek olarak dakikada 10 istekle
    sınırlıdır (tek export isteği yüzlerce/binlerce satıra denk gelir, diğer
    /api/v1 endpoint'leriyle karşılaştırılamaz).
    """
    if not user or user_effective_tier(user) != UserTier.ENTERPRISE:
        raise HTTPException(
            status_code=403,
            detail="Ham veri export Enterprise plan gerektirir. / Raw data export requires an Enterprise plan.",
        )
    df = datetime.combine(date_from, dtime.min, tzinfo=timezone.utc) if date_from else None
    dt = datetime.combine(date_to, dtime.max, tzinfo=timezone.utc) if date_to else None
    articles = service.export_articles(settings.export_max_rows, source, sentiment, topic, min_quality, df, dt)
    record_security_event(db, request, EventCategory.ACCESS, EventType.DATA_EXPORT,
                          user_id=user.id, email=user.email, detail=f"format={format} rows={len(articles)}")

    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    if format == "json":
        payload = json.dumps([_export_row(a) for a in articles], ensure_ascii=False, indent=2)
        return Response(
            content=payload,
            media_type="application/json",
            headers={"Content-Disposition": f'attachment; filename="nexstream_export_{stamp}.json"'},
        )

    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=_EXPORT_FIELDS)
    writer.writeheader()
    for article in articles:
        writer.writerow(_export_csv_row(article))
    return Response(
        # utf-8-sig (BOM'lu): Excel Türkçe karakterleri BOM'suz UTF-8 CSV'de bozuk gösterir.
        content=buf.getvalue().encode("utf-8-sig"),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="nexstream_export_{stamp}.csv"'},
    )


@router.get("/news/{article_id}/related", response_model=RelatedResponse)
@limiter.limit("60/minute")
def get_related_v1(
    request: Request,
    article_id: int,
    limit: int = Query(5, ge=1, le=20),
    user: Optional[User] = Depends(check_tier_limit),
    service: NewsService = Depends(get_news_service),
):
    """Entity kesişimine göre ilgili haberler (ilişki grafı) — Pro+ özelliği."""
    if not user or not tier_at_least(user_effective_tier(user), UserTier.PRO):
        raise HTTPException(
            status_code=403,
            detail="İlişki grafı Pro plan gerektirir. / Relation graph requires a Pro plan.",
        )
    return service.get_related(article_id, limit)


@router.get("/news/{article_id}/sources", response_model=StoryClusterResponse)
@limiter.limit("60/minute")
def get_story_cluster_v1(
    request: Request,
    article_id: int,
    limit: int = Query(6, ge=1, le=20),
    service: NewsService = Depends(get_news_service),
):
    """"Bu haberi kim nasıl anlatıyor" — semantik olarak aynı olayı kapsayan
    diğer kaynaklar (v2.2). Tier gating yok — herkese açık şeffaflık özelliği."""
    cluster = service.get_story_cluster(article_id, limit)
    if cluster is None:
        raise HTTPException(status_code=404, detail="Haber bulunamadı. / Article not found.")
    return cluster


@router.post("/news/ask", response_model=RagAnswerResponse)
@limiter.limit("10/minute")
def ask_question_v1(
    request: Request,
    body: AskRequest,
    user: Optional[User] = Depends(check_tier_limit),
    service: NewsService = Depends(get_news_service),
):
    """RAG tabanlı soru-cevap (roadmap #13) — kanıta dayalı, kanıt kapısı
    deterministik kodda çözülür, soru başına en fazla 1 Groq çağrısı (kanıt
    yoksa 0). Pro+ özelliği — her çağrı paylaşılan Groq kotasını tüketir,
    bu yüzden get_related'ın 60/minute'undan daha sıkı bir rate limit alır."""
    if not user or not tier_at_least(user_effective_tier(user), UserTier.PRO):
        raise HTTPException(
            status_code=403,
            detail="Soru-cevap asistanı Pro plan gerektirir. / The Q&A assistant requires a Pro plan.",
        )
    try:
        result = service.answer_question(
            body.question,
            article_id=body.article_id,
            history=[m.model_dump() for m in body.history],
            ui_language=body.language,
        )
    except QuestionAnsweringError:
        raise HTTPException(
            status_code=503,
            detail="Şu an yanıt üretemiyorum, birazdan tekrar dene. / I can't answer right now, please try again shortly.",
        )
    if result is None:
        raise HTTPException(status_code=404, detail="Haber bulunamadı. / Article not found.")
    return result
