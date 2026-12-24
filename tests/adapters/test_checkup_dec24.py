"""24 Ara 2026 tam taramasında bulunan hataların regresyon testleri."""
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from bs4 import BeautifulSoup
from pydantic import ValidationError
from pywebpush import WebPushException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from src.adapters.analysis import groq_pool
from src.adapters.analysis.groq_pool import PooledGroqAnalyzer
from src.adapters.api import auth_utils
from src.adapters.api.routers.auth_router import RegisterRequest, ResetPasswordRequest
from src.adapters.api.routers.subscription_router import SubscribeRequest
from src.adapters.notifications import pywebpush_adapter
from src.adapters.repositories.news_repository import NewsRepository
from src.adapters.repositories.orm_models import NewsORM, UserORM
from src.adapters.repositories.user_repository import UserRepository
from src.adapters.scrapers.rss_scrapers import BaseRssScraper, CNNTurkScraper, _corrected_pub_date
from src.domain.models.article import Article
from src.domain.models.user import User
from src.domain.ports.analysis_port import AnalysisError


@pytest.fixture
def db():
    engine = create_engine("sqlite://")
    NewsORM.__table__.create(engine)
    UserORM.__table__.create(engine)
    session = sessionmaker(bind=engine)()
    yield session
    session.close()


def _article(url="https://x/1", title="Başlık"):
    return Article(title=title, source="AA", url=url, content="metin")


def test_article_saved_without_analysis_is_found_as_pending(db):
    """entities=None JSON 'null' yazılırsa IS NULL bulmaz, haber hiç analiz edilmez."""
    repo = NewsRepository(db)
    article = _article()
    assert repo.save_article(article)
    assert [a.id for a in repo.get_unanalyzed_articles(5)] == [article.id]
    article.entities = {"persons": []}
    assert repo.update_article_analysis(article)
    assert repo.get_unanalyzed_articles(5) == []


def test_long_title_is_stored(db):
    repo = NewsRepository(db)
    assert repo.save_article(_article(title="a" * 400))
    assert len(repo.get_latest_news(1)[0].title) == 255


def test_max_id(db):
    repo = NewsRepository(db)
    assert repo.get_max_id() == 0
    repo.save_article(_article("https://x/1"))
    repo.save_article(_article("https://x/2"))
    assert repo.get_max_id() == 2


def test_email_lookup_ignores_case_and_spaces(db):
    db.add(UserORM(email="ali@x.com", password_hash="h"))
    db.commit()
    assert UserRepository(db).get_by_email(" Ali@X.com ").email == "ali@x.com"


def _item(date):
    return BeautifulSoup(f"<item><pubDate>{date}</pubDate></item>", "xml").find("item")


def test_cnn_turk_local_time_labelled_gmt_is_corrected():
    fixed = _corrected_pub_date(_item("Wed, 23 Dec 2026 17:00:14 GMT"), CNNTurkScraper.pub_date_offset)
    assert fixed == datetime(2026, 12, 23, 14, 0, 14, tzinfo=timezone.utc)


def test_future_publish_date_is_clamped_to_now():
    future = datetime.now(timezone.utc) + timedelta(hours=3)
    fixed = _corrected_pub_date(_item(future.isoformat()), BaseRssScraper.pub_date_offset)
    assert fixed <= datetime.now(timezone.utc)


@pytest.mark.parametrize("active", [True, False])
def test_banned_user_cannot_authenticate(active):
    user = User(id=1, email="a@x.com", password_hash="h", is_active=active)
    session = SimpleNamespace(expires_at=datetime.now(timezone.utc) + timedelta(hours=1), user_id=1)
    repo = MagicMock()
    repo.get_by_api_key.return_value = repo.get_by_id.return_value = user
    repo.get_session.return_value = session
    with patch.object(auth_utils, "UserRepository", return_value=repo):
        by_key = auth_utils.get_optional_user(None, None, "nxs_k", MagicMock())
        by_session = auth_utils.get_optional_user("tok", None, None, MagicMock())
    expected = user if active else None
    assert by_key is expected and by_session is expected


@pytest.mark.parametrize("verified", [True, False])
def test_owner_list_requires_a_verified_email(verified):
    user = User(id=1, email="boss@x.com", password_hash="h", email_verified=verified)
    with patch.object(auth_utils, "settings", SimpleNamespace(owner_email_set={"boss@x.com"}, admin_email_set={"boss@x.com"})):
        assert auth_utils.has_owner_role(user) is verified
        assert auth_utils.has_admin_role(user) is verified


def test_short_passwords_are_rejected_by_the_server():
    with pytest.raises(ValidationError):
        RegisterRequest(email="a@x.com", password="1234567")
    with pytest.raises(ValidationError):
        ResetPasswordRequest(token="t", password="")


@pytest.mark.parametrize("keywords", [["k"] * 51, ["k" * 65]])
def test_subscription_lists_are_bounded(keywords):
    with pytest.raises(ValidationError):
        SubscribeRequest(email="a@x.com", keywords=keywords)


@pytest.mark.parametrize("error,keep", [
    (WebPushException("gone", response=MagicMock(status_code=410)), False),
    (WebPushException("busy", response=MagicMock(status_code=429)), True),
    (WebPushException("down", response=MagicMock(status_code=500)), True),
    (ConnectionError("net"), True),
])
def test_only_dead_push_subscriptions_are_dropped(error, keep):
    sub = SimpleNamespace(endpoint="https://p/1", p256dh="k", auth="a")
    with patch.object(pywebpush_adapter, "webpush", side_effect=error) as send:
        assert pywebpush_adapter.PyWebPushAdapter().send(sub, "t", "b", "u") is keep
    assert send.call_args.kwargs["timeout"] == 10


def _pool(**outcomes):
    pool = PooledGroqAnalyzer(list(outcomes), sleep=lambda s: None)
    pool._analyzers = {m: MagicMock(analyze_or_raise=MagicMock(**kw)) for m, kw in outcomes.items()}
    return pool


def test_pool_skips_a_removed_model():
    groq_pool._cooldown_until.clear()
    try:
        assert _pool(a={"side_effect": AnalysisError("404")}, b={"return_value": "ok"}).analyze_or_raise("x") == "ok"
        groq_pool._cooldown_until.clear()
        with pytest.raises(AnalysisError):
            _pool(a={"side_effect": AnalysisError("404")}).analyze_or_raise("x")
    finally:
        groq_pool._cooldown_until.clear()
