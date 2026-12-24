"""Rol tabanlı admin yetkilendirme testleri (v1.13, user/moderator/admin).

`require_admin` iki yolu kabul eder: paylaşımlı X-API-Key (makine-makine)
ve admin kullanıcı oturumu (users.role="admin" VEYA ADMIN_EMAILS bootstrap).
`require_moderator` ayrıca moderator rolünü de kabul eder (görüntüleme).
Ek olarak `get_optional_user`'ın X-User-Key çözümlemesi test edilir.
"""

import pytest
from unittest.mock import patch, MagicMock

from fastapi import HTTPException

from src.adapters.api.auth_utils import (
    get_optional_user,
    has_admin_role,
    has_moderator_role,
    require_admin,
    require_moderator,
)
from src.domain.models.user import User, UserTier, UserRole
from src.infrastructure.config.database import get_db
from src.infrastructure.config.settings import settings


def _make_user(is_admin=False, email="user@test.com", api_key=None, role=None):
    """`is_admin=True` eski testlerle uyum için `role=admin`'e eşlenir."""
    if role is None:
        role = UserRole.ADMIN if is_admin else UserRole.USER
    return User(
        id=1, email=email, password_hash="h",
        tier=UserTier.FREE, role=role, api_key=api_key,
    )


# ── has_admin_role ────────────────────────────────────────────────────────────

def test_admin_flag_grants_role():
    assert has_admin_role(_make_user(is_admin=True)) is True


def test_regular_user_has_no_role():
    assert has_admin_role(_make_user(is_admin=False)) is False


def test_admin_emails_env_bootstraps_role():
    """DB'de role=user olsa bile ADMIN_EMAILS listesi yetki verir."""
    user = _make_user(is_admin=False, email="Boss@Company.com")
    user.email_verified = True
    with patch.object(settings, "admin_emails", "boss@company.com, other@x.com"):
        assert has_admin_role(user) is True


# ── has_moderator_role ──────────────────────────────────────────────────────────

def test_moderator_role_grants_moderator_access():
    assert has_moderator_role(_make_user(role=UserRole.MODERATOR)) is True


def test_moderator_role_does_not_grant_admin_access():
    assert has_admin_role(_make_user(role=UserRole.MODERATOR)) is False


def test_admin_role_also_grants_moderator_access():
    assert has_moderator_role(_make_user(role=UserRole.ADMIN)) is True


def test_plain_user_has_no_moderator_access():
    assert has_moderator_role(_make_user(role=UserRole.USER)) is False


def test_require_moderator_accepts_moderator_session():
    require_moderator(x_api_key=None, user=_make_user(role=UserRole.MODERATOR))


def test_require_moderator_rejects_plain_user_with_403():
    with pytest.raises(HTTPException) as exc:
        require_moderator(x_api_key=None, user=_make_user(role=UserRole.USER))
    assert exc.value.status_code == 403


# ── require_admin (unit) ──────────────────────────────────────────────────────

def test_require_admin_accepts_valid_api_key():
    # X-API-Key geçerliyse kullanıcı oturumu hiç gerekmez
    require_admin(x_api_key=settings.api_key, user=None)


def test_require_admin_accepts_admin_session():
    require_admin(x_api_key=None, user=_make_user(is_admin=True))


def test_require_admin_rejects_anonymous_with_401():
    with pytest.raises(HTTPException) as exc:
        require_admin(x_api_key=None, user=None)
    assert exc.value.status_code == 401


def test_require_admin_rejects_non_admin_user_with_403():
    """Kimliği belli ama yetkisiz kullanıcı 403 alır (401 değil)."""
    with pytest.raises(HTTPException) as exc:
        require_admin(x_api_key=None, user=_make_user(is_admin=False))
    assert exc.value.status_code == 403


def test_require_admin_rejects_wrong_api_key():
    with pytest.raises(HTTPException) as exc:
        require_admin(x_api_key="wrong-key", user=None)
    assert exc.value.status_code == 401


from src.adapters.api.auth_utils import has_owner_role, effective_role, user_effective_tier, require_owner
from src.domain.models.user import UserTier


# ── has_owner_role / effective_role (owner) ─────────────────────────────────

def test_owner_role_flag_grants_owner():
    assert has_owner_role(_make_user(role=UserRole.OWNER)) is True


def test_owner_emails_env_bootstraps_owner_without_db_role():
    user = _make_user(email="Boss@Company.com")  # role stays USER in DB
    user.email_verified = True
    with patch.object(settings, "owner_emails", "boss@company.com"):
        assert has_owner_role(user) is True


def test_regular_admin_is_not_owner():
    assert has_owner_role(_make_user(is_admin=True)) is False


def test_has_admin_role_covers_owner():
    """owner ⊃ admin — owner'ın admin endpoint'lerine erişimi kesilmemeli."""
    assert has_admin_role(_make_user(role=UserRole.OWNER)) is True


def test_effective_role_reports_owner():
    assert effective_role(_make_user(role=UserRole.OWNER)) == "owner"


def test_effective_role_owner_emails_bootstrap_reports_owner_not_admin():
    user = _make_user(email="boss@company.com")
    user.email_verified = True
    with patch.object(settings, "owner_emails", "boss@company.com"):
        assert effective_role(user) == "owner"


# ── user_effective_tier ──────────────────────────────────────────────────────

def test_user_effective_tier_owner_is_enterprise_regardless_of_db_tier():
    owner = User(id=1, email="o@test.com", password_hash="h", tier=UserTier.FREE, role=UserRole.OWNER)
    assert user_effective_tier(owner) == UserTier.ENTERPRISE


def test_user_effective_tier_non_owner_keeps_db_tier():
    user = User(id=2, email="u@test.com", password_hash="h", tier=UserTier.PRO, role=UserRole.USER)
    assert user_effective_tier(user) == UserTier.PRO


# ── require_owner ────────────────────────────────────────────────────────────

def test_require_owner_accepts_valid_api_key():
    require_owner(x_api_key=settings.api_key, user=None)


def test_require_owner_accepts_owner_session():
    require_owner(x_api_key=None, user=_make_user(role=UserRole.OWNER))


def test_require_owner_rejects_admin_with_403():
    with pytest.raises(HTTPException) as exc:
        require_owner(x_api_key=None, user=_make_user(is_admin=True))
    assert exc.value.status_code == 403


def test_require_owner_rejects_anonymous_with_401():
    with pytest.raises(HTTPException) as exc:
        require_owner(x_api_key=None, user=None)
    assert exc.value.status_code == 401


# ── require_admin (integration — /admin/usage) ────────────────────────────────

def test_admin_endpoint_accessible_with_admin_session(app_client):
    admin = _make_user(is_admin=True)
    app_client.app.dependency_overrides[get_optional_user] = lambda: admin
    app_client.app.dependency_overrides[get_db] = lambda: MagicMock()
    try:
        with patch("src.adapters.api.routers.admin_router.UserRepository") as MockRepo:
            repo = MagicMock()
            repo.get_usage_stats.return_value = []
            MockRepo.return_value = repo
            resp = app_client.get("/admin/usage")
    finally:
        app_client.app.dependency_overrides.pop(get_optional_user, None)
        app_client.app.dependency_overrides.pop(get_db, None)

    assert resp.status_code == 200


def test_admin_endpoint_accessible_with_moderator_session(app_client):
    """Moderator, admin router'ının GÖRÜNTÜLEME uçlarına erişebilir (require_moderator)."""
    moderator = _make_user(role=UserRole.MODERATOR)
    app_client.app.dependency_overrides[get_optional_user] = lambda: moderator
    app_client.app.dependency_overrides[get_db] = lambda: MagicMock()
    try:
        with patch("src.adapters.api.routers.admin_router.UserRepository") as MockRepo:
            repo = MagicMock()
            repo.get_usage_stats.return_value = []
            MockRepo.return_value = repo
            resp = app_client.get("/admin/usage")
    finally:
        app_client.app.dependency_overrides.pop(get_optional_user, None)
        app_client.app.dependency_overrides.pop(get_db, None)

    assert resp.status_code == 200


def test_sponsor_write_rejected_for_moderator_session(app_client):
    """Moderator görüntüleyebilir ama sponsor CRUD gibi yazma işlemleri admin ister."""
    moderator = _make_user(role=UserRole.MODERATOR)
    app_client.app.dependency_overrides[get_optional_user] = lambda: moderator
    app_client.app.dependency_overrides[get_db] = lambda: MagicMock()
    try:
        resp = app_client.post("/admin/sponsors", json={
            "name": "X", "url": "https://x.com", "message": "m",
            "active_from": "2026-01-01T00:00:00Z", "active_until": "2026-02-01T00:00:00Z",
        })
    finally:
        app_client.app.dependency_overrides.pop(get_optional_user, None)
        app_client.app.dependency_overrides.pop(get_db, None)

    assert resp.status_code == 403


def test_admin_endpoint_403_for_regular_user_session(app_client):
    user = _make_user(is_admin=False)
    app_client.app.dependency_overrides[get_optional_user] = lambda: user
    try:
        resp = app_client.get("/admin/usage")
    finally:
        app_client.app.dependency_overrides.pop(get_optional_user, None)

    assert resp.status_code == 403


# ── X-User-Key kimlik çözümleme ───────────────────────────────────────────────

def test_get_optional_user_resolves_user_key():
    expected = _make_user(api_key="nxs_secret")
    with patch("src.adapters.api.auth_utils.UserRepository") as MockRepo:
        repo = MagicMock()
        repo.get_by_api_key.return_value = expected
        MockRepo.return_value = repo
        result = get_optional_user(x_session_token=None, session_cookie=None, x_user_key="nxs_secret", db=MagicMock())

    assert result is expected
    repo.get_by_api_key.assert_called_once_with("nxs_secret")


def test_get_optional_user_invalid_key_returns_none():
    with patch("src.adapters.api.auth_utils.UserRepository") as MockRepo:
        repo = MagicMock()
        repo.get_by_api_key.return_value = None
        MockRepo.return_value = repo
        result = get_optional_user(x_session_token=None, session_cookie=None, x_user_key="nxs_bogus", db=MagicMock())

    assert result is None


def test_get_optional_user_session_takes_priority_over_key():
    """Hem session hem anahtar geldiyse session kazanır."""
    session_user = _make_user(email="session@test.com")
    with patch("src.adapters.api.auth_utils.UserRepository") as MockRepo, \
         patch("src.adapters.api.auth_utils.resolve_session_user", return_value=session_user):
        MockRepo.return_value = MagicMock()
        result = get_optional_user(x_session_token="tok", session_cookie=None, x_user_key="nxs_k", db=MagicMock())

    assert result is session_user


def test_get_optional_user_cookie_used_when_no_header():
    """Header yoksa cookie'den çözülür — SSR/tarayıcı senaryosu."""
    session_user = _make_user(email="cookie@test.com")
    with patch("src.adapters.api.auth_utils.UserRepository") as MockRepo, \
         patch("src.adapters.api.auth_utils.resolve_session_user", return_value=session_user) as mock_resolve:
        MockRepo.return_value = MagicMock()
        result = get_optional_user(x_session_token=None, session_cookie="cookie_tok", x_user_key=None, db=MagicMock())

    assert result is session_user
    mock_resolve.assert_called_once_with(MockRepo.return_value, "cookie_tok")


def test_get_optional_user_anonymous_returns_none():
    result = get_optional_user(x_session_token=None, session_cookie=None, x_user_key=None, db=MagicMock())
    assert result is None
