"""/account self-service endpoint testleri (v1.11).

Kullanıcının kendi kota/kullanım panelini ve kişisel API anahtarı
yönetimini doğrular. Gerçek DB yok — repository mock'lanır.
"""

from unittest.mock import patch, MagicMock

from src.adapters.api.auth_utils import get_current_user, get_optional_user
from src.domain.models.user import User, UserTier, UserRole
from src.infrastructure.config.database import get_db


def _make_user(tier=UserTier.FREE, api_key=None, uid=1, role=UserRole.USER):
    return User(id=uid, email="me@test.com", password_hash="h", tier=tier, api_key=api_key, role=role)


def _override(app_client, user):
    app_client.app.dependency_overrides[get_current_user] = lambda: user
    app_client.app.dependency_overrides[get_optional_user] = lambda: user
    app_client.app.dependency_overrides[get_db] = lambda: MagicMock()


def _clear(app_client):
    for dep in (get_current_user, get_optional_user, get_db):
        app_client.app.dependency_overrides.pop(dep, None)


# ── /account/usage ────────────────────────────────────────────────────────────

def test_usage_requires_auth(app_client):
    resp = app_client.get("/account/usage")
    assert resp.status_code == 401


def test_usage_returns_quota_summary(app_client):
    _override(app_client, _make_user(UserTier.FREE))
    try:
        with patch("src.adapters.api.routers.account_router.UserRepository") as MockRepo:
            repo = MagicMock()
            repo.get_daily_usage_count.return_value = 37
            repo.get_usage_stats.return_value = [
                {"user_id": 1, "endpoint": "/api/v1/news", "count": 30, "avg_ms": 12.5},
                {"user_id": 1, "endpoint": "/api/v1/news/search", "count": 7, "avg_ms": 80.0},
            ]
            MockRepo.return_value = repo
            resp = app_client.get("/account/usage?days=7")
    finally:
        _clear(app_client)

    assert resp.status_code == 200
    data = resp.json()
    assert data["tier"] == "free"
    assert data["daily_limit"] == 100
    assert data["used_today"] == 37
    assert data["remaining_today"] == 63
    assert data["total_requests"] == 37
    assert len(data["by_endpoint"]) == 2


def test_usage_enterprise_has_unlimited_quota(app_client):
    _override(app_client, _make_user(UserTier.ENTERPRISE))
    try:
        with patch("src.adapters.api.routers.account_router.UserRepository") as MockRepo:
            repo = MagicMock()
            repo.get_daily_usage_count.return_value = 5000
            repo.get_usage_stats.return_value = []
            MockRepo.return_value = repo
            resp = app_client.get("/account/usage")
    finally:
        _clear(app_client)

    data = resp.json()
    assert data["daily_limit"] is None
    assert data["remaining_today"] is None


def test_usage_owner_shows_unlimited_despite_free_db_tier(app_client):
    """Owner rolü Free DB tier'ına rağmen sınırsız kota gösterir."""
    _override(app_client, _make_user(UserTier.FREE, role=UserRole.OWNER))
    try:
        with patch("src.adapters.api.routers.account_router.UserRepository") as MockRepo:
            repo = MagicMock()
            repo.get_daily_usage_count.return_value = 500
            repo.get_usage_stats.return_value = []
            MockRepo.return_value = repo
            resp = app_client.get("/account/usage")
    finally:
        _clear(app_client)

    assert resp.status_code == 200
    data = resp.json()
    assert data["daily_limit"] is None
    assert data["remaining_today"] is None


def test_usage_remaining_never_negative(app_client):
    """Kota aşılmış olsa bile remaining 0'ın altına inmez."""
    _override(app_client, _make_user(UserTier.FREE))
    try:
        with patch("src.adapters.api.routers.account_router.UserRepository") as MockRepo:
            repo = MagicMock()
            repo.get_daily_usage_count.return_value = 150
            repo.get_usage_stats.return_value = []
            MockRepo.return_value = repo
            resp = app_client.get("/account/usage")
    finally:
        _clear(app_client)

    assert resp.json()["remaining_today"] == 0


# ── /account/api-key ──────────────────────────────────────────────────────────

def test_generate_api_key_requires_auth(app_client):
    resp = app_client.post("/account/api-key")
    assert resp.status_code == 401


def test_generate_api_key_returns_prefixed_key(app_client):
    _override(app_client, _make_user())
    try:
        with patch("src.adapters.api.routers.account_router.UserRepository") as MockRepo:
            repo = MagicMock()
            repo.set_api_key.return_value = True
            MockRepo.return_value = repo
            resp = app_client.post("/account/api-key")
    finally:
        _clear(app_client)

    assert resp.status_code == 201
    key = resp.json()["api_key"]
    assert key.startswith("nxs_")
    assert len(key) > 20
    repo.set_api_key.assert_called_once()


def test_revoke_api_key_clears_key(app_client):
    _override(app_client, _make_user(api_key="nxs_old"))
    try:
        with patch("src.adapters.api.routers.account_router.UserRepository") as MockRepo:
            repo = MagicMock()
            repo.set_api_key.return_value = True
            MockRepo.return_value = repo
            resp = app_client.delete("/account/api-key")
    finally:
        _clear(app_client)

    assert resp.status_code == 200
    repo.set_api_key.assert_called_once_with(1, None)


def test_get_api_key_never_returns_stored_value(app_client):
    """12 Eyl 2026: anahtar artık hash'lenmiş saklanıyor — GET ham anahtarı
    veremez (elinde yok), hash'i de sızdırmamalı; sadece var/yok bilgisi döner."""
    _override(app_client, _make_user(api_key="sha256-of-key"))
    try:
        resp = app_client.get("/account/api-key")
    finally:
        _clear(app_client)

    assert resp.status_code == 200
    assert resp.json() == {"api_key": None, "has_api_key": True}


# ── /account/newsletter ─────────────────────────────────────────────────────
# /subscriptions/{email} GET/PATCH X-API-Key ister (paylaşımlı admin anahtarı),
# bu yüzden hesap sayfası kendi verisini SESSION'la okuyabilsin diye eklendi
# (v2.1.1, 18 Ağu 2026 — kullanıcı gerçek hesabında abonelik olmadığını fark
# edince, frontend'de bu özelliği açan hiçbir form olmadığı ortaya çıktı).

def test_newsletter_requires_auth(app_client):
    resp = app_client.get("/account/newsletter")
    assert resp.status_code == 401


def test_newsletter_not_subscribed(app_client):
    _override(app_client, _make_user())
    try:
        with patch("src.adapters.api.routers.account_router.SubscriberRepository") as MockRepo:
            repo = MagicMock()
            repo.get_by_email.return_value = None
            MockRepo.return_value = repo
            resp = app_client.get("/account/newsletter")
    finally:
        _clear(app_client)

    assert resp.status_code == 200
    assert resp.json() == {"subscribed": False}


def test_newsletter_returns_current_preferences(app_client):
    from src.domain.models.subscriber import Subscriber

    _override(app_client, _make_user())
    try:
        with patch("src.adapters.api.routers.account_router.SubscriberRepository") as MockRepo:
            repo = MagicMock()
            repo.get_by_email.return_value = Subscriber(
                email="me@test.com", keywords=["deprem"], preferred_sources=["TRT Haber"],
                preferred_topics=["Politics"], language="TR", frequency="daily", is_active=True,
            )
            MockRepo.return_value = repo
            resp = app_client.get("/account/newsletter")
    finally:
        _clear(app_client)

    assert resp.status_code == 200
    body = resp.json()
    assert body["subscribed"] is True
    assert body["frequency"] == "daily"
    assert body["keywords"] == ["deprem"]
    assert body["preferred_sources"] == ["TRT Haber"]
    assert body["preferred_topics"] == ["Politics"]


def test_newsletter_inactive_subscription_shown_as_not_subscribed(app_client):
    from src.domain.models.subscriber import Subscriber

    _override(app_client, _make_user())
    try:
        with patch("src.adapters.api.routers.account_router.SubscriberRepository") as MockRepo:
            repo = MagicMock()
            repo.get_by_email.return_value = Subscriber(email="me@test.com", is_active=False)
            MockRepo.return_value = repo
            resp = app_client.get("/account/newsletter")
    finally:
        _clear(app_client)

    assert resp.status_code == 200
    assert resp.json() == {"subscribed": False}


# ── DELETE /account (hesap silme, v2.1.2) ───────────────────────────────────────

def test_delete_account_requires_auth(app_client):
    resp = app_client.request("DELETE", "/account", json={"password": "x"})
    assert resp.status_code == 401


def test_delete_account_wrong_password_returns_401(app_client):
    _override(app_client, _make_user())
    try:
        with patch("src.adapters.api.routers.account_router.verify_password", return_value=False), \
             patch("src.adapters.api.routers.account_router.UserRepository") as MockRepo:
            repo = MagicMock()
            MockRepo.return_value = repo
            resp = app_client.request("DELETE", "/account", json={"password": "wrong"})
    finally:
        _clear(app_client)

    assert resp.status_code == 401
    repo.delete_user.assert_not_called()


def test_delete_account_blocks_owner_role(app_client):
    _override(app_client, _make_user(role=UserRole.OWNER))
    try:
        with patch("src.adapters.api.routers.account_router.verify_password", return_value=True), \
             patch("src.adapters.api.routers.account_router.UserRepository") as MockRepo:
            repo = MagicMock()
            MockRepo.return_value = repo
            resp = app_client.request("DELETE", "/account", json={"password": "correct"})
    finally:
        _clear(app_client)

    assert resp.status_code == 403
    repo.delete_user.assert_not_called()


def test_delete_account_success_deletes_user_and_subscription_and_clears_cookie(app_client):
    _override(app_client, _make_user(uid=42))
    try:
        with patch("src.adapters.api.routers.account_router.verify_password", return_value=True), \
             patch("src.adapters.api.routers.account_router.UserRepository") as MockUserRepo, \
             patch("src.adapters.api.routers.account_router.SubscriberRepository") as MockSubRepo, \
             patch("src.adapters.api.routers.account_router.PushSubscriptionRepository") as MockPushRepo:
            user_repo = MagicMock()
            user_repo.delete_user.return_value = True
            MockUserRepo.return_value = user_repo
            sub_repo = MagicMock()
            MockSubRepo.return_value = sub_repo
            push_repo = MagicMock()
            MockPushRepo.return_value = push_repo
            resp = app_client.request("DELETE", "/account", json={"password": "correct"})
    finally:
        _clear(app_client)

    assert resp.status_code == 200
    user_repo.delete_user.assert_called_once_with(42)
    sub_repo.delete_by_email.assert_called_once_with("me@test.com")
    push_repo.delete_by_email.assert_called_once_with("me@test.com")
    assert "nxs_session" in resp.headers.get("set-cookie", "")


def test_delete_account_cancels_active_stripe_subscription(app_client):
    """stripe_customer_id doluysa aktif abonelik iptali tetiklenmeli."""
    user = _make_user(uid=1)
    user.stripe_customer_id = "cus_abc123"
    _override(app_client, user)
    try:
        with patch("src.adapters.api.routers.account_router.verify_password", return_value=True), \
             patch("src.adapters.api.routers.account_router.UserRepository") as MockUserRepo, \
             patch("src.adapters.api.routers.account_router.SubscriberRepository"), \
             patch("src.adapters.api.routers.account_router.PushSubscriptionRepository"), \
             patch("src.adapters.api.routers.account_router._cancel_active_subscriptions") as mock_cancel:
            user_repo = MagicMock()
            user_repo.delete_user.return_value = True
            MockUserRepo.return_value = user_repo
            resp = app_client.request("DELETE", "/account", json={"password": "correct"})
    finally:
        _clear(app_client)

    assert resp.status_code == 200
    mock_cancel.assert_called_once_with("cus_abc123")


def test_delete_account_skips_stripe_cancel_when_no_customer_id(app_client):
    _override(app_client, _make_user())
    try:
        with patch("src.adapters.api.routers.account_router.verify_password", return_value=True), \
             patch("src.adapters.api.routers.account_router.UserRepository") as MockUserRepo, \
             patch("src.adapters.api.routers.account_router.SubscriberRepository"), \
             patch("src.adapters.api.routers.account_router.PushSubscriptionRepository"), \
             patch("src.adapters.api.routers.account_router._cancel_active_subscriptions") as mock_cancel:
            user_repo = MagicMock()
            user_repo.delete_user.return_value = True
            MockUserRepo.return_value = user_repo
            resp = app_client.request("DELETE", "/account", json={"password": "correct"})
    finally:
        _clear(app_client)

    assert resp.status_code == 200
    mock_cancel.assert_not_called()


# ── _cancel_active_subscriptions yardımcı fonksiyonu ────────────────────────────

def test_cancel_active_subscriptions_noop_when_stripe_not_configured():
    from src.adapters.api.routers.account_router import _cancel_active_subscriptions

    with patch("src.adapters.api.routers.account_router.settings") as ms:
        ms.stripe_secret_key = ""
        with patch("stripe.Subscription.list") as mock_list:
            _cancel_active_subscriptions("cus_abc123")
    mock_list.assert_not_called()


def test_cancel_active_subscriptions_cancels_each_active_subscription():
    from src.adapters.api.routers.account_router import _cancel_active_subscriptions

    mock_sub = MagicMock(id="sub_1")
    mock_list_result = MagicMock()
    mock_list_result.auto_paging_iter.return_value = [mock_sub]

    with patch("src.adapters.api.routers.account_router.settings") as ms:
        ms.stripe_secret_key = "sk_test_xxx"
        with patch("stripe.Subscription.list", return_value=mock_list_result) as mock_list, \
             patch("stripe.Subscription.cancel") as mock_cancel:
            _cancel_active_subscriptions("cus_abc123")

    mock_list.assert_called_once_with(customer="cus_abc123", status="active")
    mock_cancel.assert_called_once_with("sub_1")


# ── /account/saved (bookmarks, v2.2) ────────────────────────────────────────

def test_list_saved_requires_auth(app_client):
    resp = app_client.get("/account/saved")
    assert resp.status_code == 401


def test_list_saved_returns_articles_in_saved_order(app_client):
    from src.domain.models.article import Article
    from datetime import datetime, timezone

    _override(app_client, _make_user())
    try:
        with patch("src.adapters.api.routers.account_router.SavedArticleRepository") as MockSaved, \
             patch("src.adapters.api.routers.account_router.NewsRepository") as MockNews:
            saved_repo = MagicMock()
            saved_repo.list_saved_article_ids.return_value = [3, 1]
            MockSaved.return_value = saved_repo
            news_repo = MagicMock()
            news_repo.get_articles_by_ids.return_value = [
                Article(id=1, title="Bir", source="BBC", url="u1", content="c",
                        created_at=datetime.now(timezone.utc)),
                Article(id=3, title="Üç", source="BBC", url="u3", content="c",
                        created_at=datetime.now(timezone.utc)),
            ]
            MockNews.return_value = news_repo
            resp = app_client.get("/account/saved")
    finally:
        _clear(app_client)

    assert resp.status_code == 200
    ids = [a["id"] for a in resp.json()]
    assert ids == [3, 1]   # saved_article_ids sırası korunmalı, DB dönüş sırası değil


def test_save_article_requires_auth(app_client):
    resp = app_client.post("/account/saved/1")
    assert resp.status_code == 401


def test_save_article_404_when_article_missing(app_client):
    _override(app_client, _make_user())
    try:
        with patch("src.adapters.api.routers.account_router.NewsRepository") as MockNews:
            news_repo = MagicMock()
            news_repo.get_article_by_id.return_value = None
            MockNews.return_value = news_repo
            resp = app_client.post("/account/saved/999")
    finally:
        _clear(app_client)

    assert resp.status_code == 404


def test_save_article_success(app_client):
    from src.domain.models.article import Article
    from datetime import datetime, timezone

    _override(app_client, _make_user())
    try:
        with patch("src.adapters.api.routers.account_router.NewsRepository") as MockNews, \
             patch("src.adapters.api.routers.account_router.SavedArticleRepository") as MockSaved:
            news_repo = MagicMock()
            news_repo.get_article_by_id.return_value = Article(
                id=42, title="T", source="BBC", url="u", content="c",
                created_at=datetime.now(timezone.utc))
            MockNews.return_value = news_repo
            saved_repo = MagicMock()
            saved_repo.save.return_value = True
            MockSaved.return_value = saved_repo
            resp = app_client.post("/account/saved/42")
    finally:
        _clear(app_client)

    assert resp.status_code == 200
    assert resp.json() == {"saved": True}
    saved_repo.save.assert_called_once_with(1, 42)


def test_unsave_article_requires_auth(app_client):
    resp = app_client.delete("/account/saved/1")
    assert resp.status_code == 401


def test_unsave_article_success(app_client):
    _override(app_client, _make_user())
    try:
        with patch("src.adapters.api.routers.account_router.SavedArticleRepository") as MockSaved:
            saved_repo = MagicMock()
            saved_repo.unsave.return_value = True
            MockSaved.return_value = saved_repo
            resp = app_client.delete("/account/saved/42")
    finally:
        _clear(app_client)

    assert resp.status_code == 200
    assert resp.json() == {"saved": False}
    saved_repo.unsave.assert_called_once_with(1, 42)


def test_cancel_active_subscriptions_swallows_stripe_errors():
    """Stripe API hata verirse hesap silme akışını bloklamamalı — sessizce loglanır."""
    from src.adapters.api.routers.account_router import _cancel_active_subscriptions

    with patch("src.adapters.api.routers.account_router.settings") as ms:
        ms.stripe_secret_key = "sk_test_xxx"
        with patch("stripe.Subscription.list", side_effect=Exception("Stripe down")):
            _cancel_active_subscriptions("cus_abc123")  # exception fırlatmamalı


# ── /account/push-subscription ──────────────────────────────────────────────

def test_create_push_subscription_requires_auth(app_client):
    resp = app_client.post("/account/push-subscription", json={
        "endpoint": "https://fcm.googleapis.com/1", "keys": {"p256dh": "k", "auth": "a"},
    })
    assert resp.status_code == 401


def test_create_push_subscription_blocks_free_tier(app_client):
    _override(app_client, _make_user(UserTier.FREE))
    try:
        resp = app_client.post("/account/push-subscription", json={
            "endpoint": "https://fcm.googleapis.com/1", "keys": {"p256dh": "k", "auth": "a"},
        })
    finally:
        _clear(app_client)

    assert resp.status_code == 403


def test_create_push_subscription_saves_with_current_user_email(app_client):
    _override(app_client, _make_user(UserTier.PRO))
    try:
        with patch("src.adapters.api.routers.account_router.PushSubscriptionRepository") as MockRepo:
            repo = MagicMock()
            MockRepo.return_value = repo
            resp = app_client.post("/account/push-subscription", json={
                "endpoint": "https://fcm.googleapis.com/1", "keys": {"p256dh": "k", "auth": "a"},
            })
    finally:
        _clear(app_client)

    assert resp.status_code == 201
    saved_sub = repo.save.call_args[0][0]
    assert saved_sub.email == "me@test.com"
    assert saved_sub.endpoint == "https://fcm.googleapis.com/1"
    assert saved_sub.p256dh == "k"
    assert saved_sub.auth == "a"


def test_delete_push_subscription_requires_auth(app_client):
    resp = app_client.request("DELETE", "/account/push-subscription", json={"endpoint": "x"})
    assert resp.status_code == 401


def test_delete_push_subscription_removes_own_endpoint(app_client):
    from src.domain.models.push_subscription import PushSubscription
    _override(app_client, _make_user(UserTier.PRO))
    try:
        with patch("src.adapters.api.routers.account_router.PushSubscriptionRepository") as MockRepo:
            repo = MagicMock()
            repo.get_by_email.return_value = [
                PushSubscription(email="me@test.com", endpoint="https://fcm.googleapis.com/1", p256dh="k", auth="a"),
            ]
            MockRepo.return_value = repo
            resp = app_client.request(
                "DELETE", "/account/push-subscription",
                json={"endpoint": "https://fcm.googleapis.com/1"},
            )
    finally:
        _clear(app_client)

    assert resp.status_code == 200
    repo.get_by_email.assert_called_once_with("me@test.com")
    repo.delete_by_endpoint.assert_called_once_with("https://fcm.googleapis.com/1")


def test_delete_push_subscription_refuses_someone_elses_endpoint(app_client):
    """IDOR koruması: endpoint mevcut kullanıcıya ait değilse silinmemeli."""
    _override(app_client, _make_user(UserTier.PRO))
    try:
        with patch("src.adapters.api.routers.account_router.PushSubscriptionRepository") as MockRepo:
            repo = MagicMock()
            repo.get_by_email.return_value = []  # bu kullanıcının hiç aboneliği yok
            MockRepo.return_value = repo
            resp = app_client.request(
                "DELETE", "/account/push-subscription",
                json={"endpoint": "https://fcm.googleapis.com/someone-elses-device"},
            )
    finally:
        _clear(app_client)

    assert resp.status_code == 200   # idempotent — hata değil, sessizce no-op
    repo.delete_by_endpoint.assert_not_called()
