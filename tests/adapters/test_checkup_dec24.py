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
    sub = SimpleNamespace(endpoint="https://fcm.googleapis.com/1", p256dh="k", auth="a")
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


@pytest.mark.parametrize("url,allowed", [
    ("https://fcm.googleapis.com/fcm/send/abc", True),
    ("https://wns2-am3p.notify.windows.com/w/?token=x", True),
    ("https://web.push.apple.com/x", True),
    ("http://fcm.googleapis.com/x", False),
    ("http://chromadb:8000/api", False),
    ("https://169.254.169.254/", False),
    ("https://fcm.googleapis.com.evil.com/x", False),
    ("https://evilnotify.windows.com/x", False),
    ("https://fcm.googleapis.com@evil.com/x", False),
    ("https://fcm.googleapis.com:8000/x", False),
    ("https://fcm.googleapis.com:bad/x", False),
])
def test_push_goes_only_to_known_push_services(url, allowed):
    from src.domain.policies.push_endpoint_policy import is_allowed_push_endpoint
    assert is_allowed_push_endpoint(url) is allowed
    sub = SimpleNamespace(endpoint=url, p256dh="k", auth="a")
    with patch.object(pywebpush_adapter, "webpush") as send:
        assert pywebpush_adapter.PyWebPushAdapter().send(sub, "t", "b", "u") is allowed
    assert send.called is allowed


@pytest.mark.parametrize("session_user,status", [(None, 403), (2, 403), (1, 200)])
def test_privileged_address_is_verified_only_from_its_own_session(app_client, session_user, status):
    from fastapi.testclient import TestClient
    from src.adapters.api.routers import auth_router
    from src.main import app
    from src.infrastructure.config.database import get_db

    boss = User(id=1, email="boss@x.com", password_hash="h")
    repo = MagicMock()
    repo.get_verification_token.return_value = SimpleNamespace(
        used=False, user_id=1, expires_at=datetime.now(timezone.utc) + timedelta(hours=1))
    repo.get_by_id.return_value = boss
    current = User(id=session_user, email="z@x.com", password_hash="h") if session_user else None
    app.dependency_overrides[auth_router.get_optional_user] = lambda: current
    app.dependency_overrides[get_db] = lambda: MagicMock()
    try:
        with patch.object(auth_router, "UserRepository", return_value=repo), \
             patch.object(auth_router.settings, "owner_emails", "boss@x.com"):
            assert TestClient(app).post("/auth/verify-email", json={"token": "t"}).status_code == status
    finally:
        app.dependency_overrides.clear()
    assert repo.mark_email_verified.called is (status == 200)


def test_quota_applies_only_to_api_key_requests():
    from fastapi import HTTPException
    user = User(id=1, email="a@x.com", password_hash="h")
    repo = MagicMock(get_daily_usage_count=MagicMock(return_value=100))
    with patch.object(auth_utils, "UserRepository", return_value=repo):
        assert auth_utils.check_tier_limit(user=user, db=MagicMock(), x_user_key=None) is user
        with pytest.raises(HTTPException) as e:
            auth_utils.check_tier_limit(user=user, db=MagicMock(), x_user_key="nxs_k")
    assert e.value.status_code == 429


@pytest.mark.parametrize("root,url,expected", [
    ("/api", "/api/api/v1/news", "/api/v1/news"),
    ("/api", "/api/admin/users", "/admin/users"),
    ("", "/api/v1/news", "/api/v1/news"),
])
def test_app_path_ignores_the_proxy_prefix(app_client, root, url, expected):
    from src.main import app_path
    assert app_path(SimpleNamespace(url=SimpleNamespace(path=url), scope={"root_path": root})) == expected


def test_usage_is_logged_behind_the_proxy_prefix(app_client):
    """Prod `--root-path /api` ile çalışır; testler öneksiz koştuğu için hata görünmüyordu."""
    from fastapi.testclient import TestClient
    from src import main
    from unittest.mock import AsyncMock
    with patch.object(main, "_log_api_usage", new=AsyncMock()) as log:
        TestClient(main.app, root_path="/api").get("/api/api/v1/yok", headers={"X-User-Key": "nxs_k"})
    assert log.call_args.args[:3] == ("nxs_k", "/api/v1/yok", "GET")


def test_old_usage_rows_are_deleted():
    from src.adapters.repositories.orm_models import UsageLogORM
    engine = create_engine("sqlite://")
    UsageLogORM.__table__.create(engine)
    session = sessionmaker(bind=engine)()
    now = datetime.now(timezone.utc)
    for i, days in enumerate((1, 100), 1):
        session.add(UsageLogORM(id=i, endpoint="/x", method="GET", status_code=200, response_ms=1.0, created_at=now - timedelta(days=days)))
    session.commit()
    assert UserRepository(session).delete_usage_before(now - timedelta(days=90)) == 1
    assert session.query(UsageLogORM).count() == 1


def test_pending_count(db):
    repo = NewsRepository(db)
    repo.save_article(_article("https://x/1"))
    repo.save_article(_article("https://x/2"))
    assert repo.count_unanalyzed() == 2


@pytest.mark.parametrize("keyword,title", [
    ("Israel", "Israel and Iran talks"), ("instagram", "Instagram down"), ("İRAN", "İran'da deprem"), ("ışık", "IŞIK festivali"),
])
def test_keyword_matches_in_both_languages(keyword, title):
    from src.domain.services.subscriber_matching import matched_keyword
    assert matched_keyword(_article(title=title), [keyword]) == keyword


def test_stripe_object_is_converted_to_dict():
    import stripe
    from src.adapters.api.routers.billing_router import _as_dict
    obj = stripe.StripeObject.construct_from({"customer": "c", "metadata": {"user_id": "1"}}, "k")
    assert _as_dict(obj).get("metadata", {}).get("user_id") == "1"


@pytest.mark.parametrize("previous,frequency,sent", [
    (None, "daily", True),
    (SimpleNamespace(is_active=True, frequency="daily"), "daily", False),
    (SimpleNamespace(is_active=False, frequency="daily"), "daily", True),
    (None, "never", False),
])
def test_welcome_mail_only_for_new_subscribers(app_client, previous, frequency, sent):
    from fastapi.testclient import TestClient
    from src.adapters.api.routers import subscription_router as sr
    from src.main import app
    repo = MagicMock()
    repo.get_by_email.return_value = previous
    repo.save_subscriber.return_value = SimpleNamespace(email="a@x.com", frequency=frequency, is_active=True)
    app.dependency_overrides[sr._get_repo] = lambda: repo
    app.dependency_overrides[sr._get_user_repo] = lambda: MagicMock()
    try:
        with patch.object(sr, "api_key_matches", return_value=True), patch.object(sr, "get_email_adapter") as mail:
            res = TestClient(app).post("/subscriptions/", json={"email": "a@x.com", "frequency": frequency})
    finally:
        app.dependency_overrides.clear()
    assert res.status_code == 201
    assert mail.return_value.send_welcome.called is sent


# ── Mail yağmuru ve anonim kota sınırı ───────────────────────────────────────

def test_reset_mails_stop_after_the_hourly_limit_with_the_same_answer(app_client):
    from datetime import datetime, timezone
    from src.domain.models.user import User
    user = User(id=7, email="a@example.com", password_hash="x", is_active=True, created_at=datetime.now(timezone.utc))
    with patch("src.adapters.api.routers.auth_router.UserRepository") as repo_cls, \
         patch("src.adapters.api.routers.auth_router.get_email_adapter") as adapter:
        repo_cls.return_value.get_by_email.return_value = user
        answers = [app_client.post("/auth/forgot-password", json={"email": user.email}) for _ in range(6)]
    assert {(r.status_code, r.text) for r in answers} == {(200, answers[0].text)}
    assert adapter.return_value.send_password_reset.call_count == 4


def test_mail_limit_follows_the_address_not_the_account():
    from src.adapters.api.mail_quota import reserve_mail
    assert [reserve_mail("verification", a) for a in ("a@x.com", "A@x.com ", "a@x.com", "a@x.com", "a@x.com")] == [True] * 4 + [False]
    assert reserve_mail("verification", "b@x.com") and reserve_mail("reset", "a@x.com")


def test_query_expansion_stops_at_its_budget_and_does_not_cache_the_refusal():
    from src.adapters.analysis.caching_query_expander import CachingQueryExpander
    from src.adapters.analysis.token_budget import RollingBudget
    inner, cache = MagicMock(), MagicMock()
    inner.expand.return_value = ["x"]
    cache.get.return_value = None
    expander = CachingQueryExpander(inner, cache, RollingBudget(1))
    assert expander.expand("bir") == ["x"]
    assert expander.expand("iki") == []
    assert inner.expand.call_count == 1
    assert cache.set.call_count == 1


# ── Tarama sonrası kalan hatalar ─────────────────────────────────────────────

def test_dotted_capital_i_is_not_split_into_two_words():
    from src.application.services.news_service import NewsService
    assert NewsService._tokenize("İran") == ["iran"]


def test_instant_alerts_stop_when_the_plan_or_account_ends():
    from src.adapters.repositories.orm_models import SubscriberORM
    from src.adapters.repositories.subscriber_repository import SubscriberRepository
    engine = create_engine("sqlite://")
    UserORM.__table__.create(engine)
    SubscriberORM.__table__.create(engine)
    s = sessionmaker(bind=engine)()
    for name, tier, role, active in [("pro", "pro", "user", True), ("free", "free", "user", True),
                                     ("banned", "pro", "user", False), ("owner", "free", "owner", True)]:
        s.add(UserORM(email=f"{name}@x.com", password_hash="x", tier=tier, role=role, is_active=active, email_verified=True))
        s.add(SubscriberORM(email=f"{name}@x.com", frequency="instant", keywords=["a"], is_active=True))
    s.add(UserORM(email="gunluk@x.com", password_hash="x", tier="pro", role="user", is_active=True, email_verified=True))
    s.add(SubscriberORM(email="gunluk@x.com", frequency="daily", keywords=["a"], is_active=True))
    s.add(SubscriberORM(email="yabanci@x.com", frequency="instant", keywords=["a"], is_active=True))
    s.commit()
    assert {x.email for x in SubscriberRepository(s).get_instant_alert_subscribers()} == {"pro@x.com", "owner@x.com"}


def test_story_window_is_centred_on_the_article(db):
    now = datetime.now(timezone.utc)
    for i, days in enumerate((0, 10, 11, 14)):
        db.add(NewsORM(title=f"t{i}", source="AA", url=f"u{i}", content="c", entities={"persons": ["a"]},
                       created_at=now - timedelta(days=days)))
    db.commit()
    repo = NewsRepository(db)
    assert {a.url for a in repo.get_recent_articles_with_entities(48, around=now - timedelta(days=10))} == {"u1", "u2"}
    assert {a.url for a in repo.get_recent_articles_with_entities(48)} == {"u0"}


def test_mail_tokens_are_stored_hashed():
    from src.adapters.repositories.orm_models import PasswordResetTokenORM
    from src.domain.models.user import PasswordResetToken
    engine = create_engine("sqlite://")
    PasswordResetTokenORM.__table__.create(engine)
    s = sessionmaker(bind=engine)()
    repo = UserRepository(s)
    repo.create_reset_token(PasswordResetToken(user_id=1, token="ham", expires_at=datetime.now(timezone.utc)))
    stored = s.query(PasswordResetTokenORM).one().token
    assert stored != "ham"
    assert repo.get_reset_token(stored) is None
    assert repo.get_reset_token("ham").user_id == 1
    assert [repo.mark_reset_token_used("ham"), repo.mark_reset_token_used("ham")] == [True, False]


@pytest.mark.parametrize("raw", ["99999999999999999999999999_1", "-99999999999999999999999_1", "x_1", "1_x"])
def test_broken_cursor_is_a_value_error(raw):
    from src.domain.news_cursor import decode_cursor
    with pytest.raises(ValueError):
        decode_cursor(raw)


def test_value_that_does_not_fit_the_column_is_a_400(app_client):
    from sqlalchemy.exc import DataError
    with patch("src.adapters.api.routers.auth_router.UserRepository") as repo:
        repo.return_value.get_by_email.side_effect = DataError("select", {}, Exception("out of range"))
        r = app_client.post("/auth/forgot-password", json={"email": "a@example.com"})
    assert r.status_code == 400


def test_simultaneous_registration_is_a_conflict(app_client):
    from sqlalchemy.exc import IntegrityError
    with patch("src.adapters.api.routers.auth_router.UserRepository") as repo, \
         patch("src.adapters.api.routers.auth_router._assert_deliverable_email"):
        repo.return_value.get_by_email.return_value = None
        repo.return_value.create_user.side_effect = IntegrityError("insert", {}, Exception("dup"))
        r = app_client.post("/auth/register", json={"email": "a@example.com", "password": "uzunparola1"})
    assert r.status_code == 409


def test_csv_cells_cannot_become_formulas():
    from src.adapters.api.routers.v1.news_router_v1 import _csv_safe
    assert [_csv_safe(v) for v in ("=1+1", "+x", "-x", "@x", "Haber", -0.5)] == ["'=1+1", "'+x", "'-x", "'@x", "Haber", -0.5]


def test_ipv6_visitors_are_counted_per_network():
    from src.adapters.api.limiter import rate_limit_key
    def key(ip):
        return rate_limit_key(SimpleNamespace(headers={"x-real-ip": ip}, client=None))
    assert key("2001:db8:1:2::1") == key("2001:db8:1:2:ffff::9") != key("2001:db8:1:3::1")
    assert key("203.0.113.10") == "203.0.113.10"


@pytest.mark.parametrize("url", [
    "https://evil.com\\.notify.windows.com/x", "https://evil.com\\@fcm.googleapis.com/x",
    "https://@fcm.googleapis.com/x", "https://evil.com%5c.notify.windows.com/x",
])
def test_push_allowlist_rejects_ambiguous_hosts(url):
    from src.domain.policies.push_endpoint_policy import is_allowed_push_endpoint
    assert not is_allowed_push_endpoint(url)
    assert is_allowed_push_endpoint("https://db5p.notify.windows.com/w/?token=a")
