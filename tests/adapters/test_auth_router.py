import pytest
from datetime import datetime, timezone, timedelta
from unittest.mock import patch, MagicMock
from src.domain.models.user import User, UserTier, UserSession, PasswordResetToken, EmailVerificationToken
from src.infrastructure.config.settings import settings


def _make_user(id=1, email="test@example.com", tier=UserTier.FREE, is_active=True, email_verified=False):
    return User(id=id, email=email, password_hash="$2b$12$hashed", name="Test User", tier=tier,
                is_active=is_active, email_verified=email_verified)


def _make_session(user_id=1, token="tok123", days=30):
    return UserSession(
        id=1,
        user_id=user_id,
        token=token,
        expires_at=datetime.now(timezone.utc) + timedelta(days=days),
    )


def _expired_session(user_id=1, token="tok_exp"):
    return UserSession(
        id=2,
        user_id=user_id,
        token=token,
        expires_at=datetime.now(timezone.utc) - timedelta(hours=1),
    )


def _make_reset_token(user_id=1, token="reset_tok", minutes=60, used=False):
    return PasswordResetToken(
        id=1,
        user_id=user_id,
        token=token,
        expires_at=datetime.now(timezone.utc) + timedelta(minutes=minutes),
        used=used,
    )


def _expired_reset_token(user_id=1, token="reset_tok_exp"):
    return PasswordResetToken(
        id=2,
        user_id=user_id,
        token=token,
        expires_at=datetime.now(timezone.utc) - timedelta(minutes=1),
        used=False,
    )


def _make_verification_token(user_id=1, token="verify_tok", minutes=1440, used=False):
    return EmailVerificationToken(
        id=1,
        user_id=user_id,
        token=token,
        expires_at=datetime.now(timezone.utc) + timedelta(minutes=minutes),
        used=used,
    )


def _expired_verification_token(user_id=1, token="verify_tok_exp"):
    return EmailVerificationToken(
        id=2,
        user_id=user_id,
        token=token,
        expires_at=datetime.now(timezone.utc) - timedelta(minutes=1),
        used=False,
    )


@pytest.fixture
def client(app_client):
    return app_client


@pytest.fixture(autouse=True)
def _skip_real_dns_deliverability_check(monkeypatch):
    """Kayıt endpoint'i artık DNS/MX deliverability kontrolü yapıyor (v1.14) —
    testler gerçek ağ isteği atmasın diye varsayılan olarak her e-postayı
    geçerli kabul eder. Reddetme/fail-open senaryoları kendi testlerinde
    ayrıca override eder."""
    monkeypatch.setattr(
        "src.adapters.api.routers.auth_router.validate_email", lambda *a, **k: None
    )


# ── Register ─────────────────────────────────────────────────────────────────

def test_register_creates_user(client):
    with patch("src.adapters.api.routers.auth_router.UserRepository") as MockRepo:
        repo_instance = MagicMock()
        repo_instance.get_by_email.return_value = None
        repo_instance.create_user.return_value = _make_user()
        repo_instance.create_session.return_value = _make_session()
        MockRepo.return_value = repo_instance

        resp = client.post("/auth/register", json={"email": "test@example.com", "password": "secret123"})

    assert resp.status_code == 201
    data = resp.json()
    assert "token" not in data  # HttpOnly cookie'de — body'de sızmaz
    assert data["user"]["email"] == "test@example.com"
    assert data["user"]["tier"] == "free"


def test_register_duplicate_email_returns_409(client):
    with patch("src.adapters.api.routers.auth_router.UserRepository") as MockRepo:
        repo_instance = MagicMock()
        repo_instance.get_by_email.return_value = _make_user()
        MockRepo.return_value = repo_instance

        resp = client.post("/auth/register", json={"email": "taken@example.com", "password": "secret123"})

    assert resp.status_code == 409


def test_register_invalid_email_returns_422(client):
    resp = client.post("/auth/register", json={"email": "not-an-email", "password": "secret123"})
    assert resp.status_code == 422


def test_register_tier_defaults_to_free(client):
    with patch("src.adapters.api.routers.auth_router.UserRepository") as MockRepo:
        repo_instance = MagicMock()
        repo_instance.get_by_email.return_value = None
        repo_instance.create_user.return_value = _make_user()
        repo_instance.create_session.return_value = _make_session()
        MockRepo.return_value = repo_instance

        resp = client.post("/auth/register", json={"email": "new@example.com", "password": "password1"})

    assert resp.json()["user"]["tier"] == "free"


def test_register_sets_httponly_session_cookie(client):
    with patch("src.adapters.api.routers.auth_router.UserRepository") as MockRepo:
        repo_instance = MagicMock()
        repo_instance.get_by_email.return_value = None
        repo_instance.create_user.return_value = _make_user()
        repo_instance.create_session.return_value = _make_session()
        MockRepo.return_value = repo_instance

        resp = client.post("/auth/register", json={"email": "a@b.com", "password": "password1"})

    assert "nxs_session" in resp.cookies
    assert len(resp.cookies["nxs_session"]) > 10
    set_cookie = resp.headers.get("set-cookie", "")
    assert "HttpOnly" in set_cookie
    assert "samesite=lax" in set_cookie.lower()


# ── Register: DNS/MX deliverability kontrolü (v1.14) ───────────────────────────

def test_register_rejects_domain_with_no_mail_service(client):
    """'muz@muz.com' gibi hiç mail almayan bir domain — 400 ile reddedilmeli."""
    from email_validator import EmailNotValidError
    with patch("src.adapters.api.routers.auth_router.UserRepository") as MockRepo, \
         patch("src.adapters.api.routers.auth_router.validate_email",
               side_effect=EmailNotValidError("The domain name muz.com does not accept email.")):
        repo_instance = MagicMock()
        repo_instance.get_by_email.return_value = None
        MockRepo.return_value = repo_instance

        resp = client.post("/auth/register", json={"email": "muz@muz.com", "password": "secret123"})

    assert resp.status_code == 400
    repo_instance.create_user.assert_not_called()


def test_register_dns_check_failure_does_not_block_registration(client):
    """DNS sorgusu ağ/timeout yüzünden patlarsa kayıt ENGELLENMEMELİ (fail-open)."""
    with patch("src.adapters.api.routers.auth_router.UserRepository") as MockRepo, \
         patch("src.adapters.api.routers.auth_router.validate_email",
               side_effect=TimeoutError("DNS sunucusuna ulaşılamadı")):
        repo_instance = MagicMock()
        repo_instance.get_by_email.return_value = None
        repo_instance.create_user.return_value = _make_user()
        repo_instance.create_session.return_value = _make_session()
        MockRepo.return_value = repo_instance

        resp = client.post("/auth/register", json={"email": "ok@example.com", "password": "secret123"})

    assert resp.status_code == 201


def test_register_duplicate_email_skips_dns_check(client):
    """E-posta zaten kayıtlıysa 409 döner, deliverability kontrolüne hiç gerek kalmaz."""
    with patch("src.adapters.api.routers.auth_router.UserRepository") as MockRepo, \
         patch("src.adapters.api.routers.auth_router.validate_email") as mock_validate:
        repo_instance = MagicMock()
        repo_instance.get_by_email.return_value = _make_user()
        MockRepo.return_value = repo_instance

        resp = client.post("/auth/register", json={"email": "taken@example.com", "password": "secret123"})

    assert resp.status_code == 409
    mock_validate.assert_not_called()


def test_register_normalizes_email_case_before_uniqueness_check_and_storage(client):
    """Case-variant kayıt (örn. 'Boss@Company.com') strip+lowercase edilip HEM
    uniqueness kontrolünde HEM kaydedilen kullanıcıda kullanılmalı — aksi halde
    case-sensitive uniqueness/DB lookup'ı atlatan bir kayıt, has_owner_role/
    has_admin_role'ün (auth_utils) hep lowercase karşılaştırdığı OWNER_EMAILS/
    ADMIN_EMAILS bootstrap listesiyle eşleşip ayrıcalık kazanabilirdi
    (güvenlik denetimi bulgusu)."""
    with patch("src.adapters.api.routers.auth_router.UserRepository") as MockRepo:
        repo_instance = MagicMock()
        repo_instance.get_by_email.return_value = None
        repo_instance.create_user.return_value = _make_user(email="boss@company.com")
        repo_instance.create_session.return_value = _make_session()
        MockRepo.return_value = repo_instance

        resp = client.post("/auth/register", json={"email": "Boss@Company.com", "password": "secret123"})

    assert resp.status_code == 201
    repo_instance.get_by_email.assert_called_once_with("boss@company.com")
    created_user = repo_instance.create_user.call_args[0][0]
    assert created_user.email == "boss@company.com"


def test_register_never_dials_real_smtp_when_email_adapter_left_unmocked(client):
    """27 Ağu 2026'da CANLIDA bulundu: bu dosyadaki birden fazla register testi
    (test_register_creates_user, test_register_tier_defaults_to_free, vb.)
    `get_email_adapter`'ı hiç mock'lamıyordu — `.env`'deki GERÇEK SMTP_USER/
    SMTP_PASSWORD ile her tam test koşusunda gerçek bir doğrulama maili
    gönderiliyordu (test@/new@/ok@example.com — Null MX, kullanıcının kendi
    Gmail'ine 3 bounce olarak geri döndü; Boss@Company.com ise GERÇEK bir
    şirkete gitmiş olabilirdi). 25 Ağu 2026'daki Sentry sızıntısıyla (bkz.
    conftest `_no_real_sentry_calls`) BİREBİR AYNI bug sınıfı — bu test
    conftest'e eklenen ağ-izolasyon fixture'ının smtplib.SMTP'yi GERÇEKTEN
    engellediğini kanıtlar, bireysel testlerin unutmasına güvenmez."""
    import smtplib
    assert isinstance(smtplib.SMTP, MagicMock), (
        "smtplib.SMTP patch'lenmemiş — get_email_adapter'ı mock'lamayı unutan "
        "bir test gerçek bir e-posta gönderebilir (bkz. bu testin docstring'i)"
    )


# ── Login ─────────────────────────────────────────────────────────────────────

def test_login_success_sets_session_cookie(client):
    with patch("src.adapters.api.routers.auth_router.UserRepository") as MockRepo, \
         patch("src.adapters.api.routers.auth_router._verify_password", return_value=True):
        repo_instance = MagicMock()
        repo_instance.get_by_email.return_value = _make_user()
        repo_instance.create_session.return_value = _make_session()
        MockRepo.return_value = repo_instance

        resp = client.post("/auth/login", json={"email": "test@example.com", "password": "secret"})

    assert resp.status_code == 200
    assert "token" not in resp.json()
    assert "nxs_session" in resp.cookies


def test_login_wrong_password_returns_401(client):
    with patch("src.adapters.api.routers.auth_router.UserRepository") as MockRepo, \
         patch("src.adapters.api.routers.auth_router._verify_password", return_value=False):
        repo_instance = MagicMock()
        repo_instance.get_by_email.return_value = _make_user()
        MockRepo.return_value = repo_instance

        resp = client.post("/auth/login", json={"email": "test@example.com", "password": "wrong"})

    assert resp.status_code == 401


def test_login_unknown_email_returns_401(client):
    with patch("src.adapters.api.routers.auth_router.UserRepository") as MockRepo:
        repo_instance = MagicMock()
        repo_instance.get_by_email.return_value = None
        MockRepo.return_value = repo_instance

        resp = client.post("/auth/login", json={"email": "ghost@example.com", "password": "pw"})

    assert resp.status_code == 401
    assert "nxs_session" not in resp.cookies


def test_login_unknown_email_still_runs_bcrypt_for_timing_safety(client):
    """Güvenlik denetimi: kullanıcı bulunamadığında bcrypt ÇALIŞMAMASI, yanıt
    süresinden kayıtlı e-postaların enumerate edilebildiği bir timing side-channel'dı.
    `_verify_password` artık her durumda (dummy hash üzerinde) çağrılmalı."""
    with patch("src.adapters.api.routers.auth_router.UserRepository") as MockRepo, \
         patch("src.adapters.api.routers.auth_router._verify_password") as mock_verify:
        repo_instance = MagicMock()
        repo_instance.get_by_email.return_value = None
        MockRepo.return_value = repo_instance
        mock_verify.return_value = False

        client.post("/auth/login", json={"email": "ghost@example.com", "password": "pw"})

    mock_verify.assert_called_once()
    from src.adapters.api.routers.auth_router import _DUMMY_PASSWORD_HASH
    assert mock_verify.call_args[0][1] == _DUMMY_PASSWORD_HASH


def test_login_then_me_works_via_cookie_without_header(client):
    """Login'in verdiği cookie, tarayıcı gibi TestClient tarafından otomatik
    taşınır — /auth/me'ye ayrıca header eklemeden çağrılabilmeli (SSR/tarayıcı
    davranışının birebir aynısı). `session_cookie_secure=False` (dev senaryosu)
    olmalı — yoksa Secure cookie düz HTTP'de (TestClient de dahil) hiç taşınmaz."""
    with patch.object(settings, "session_cookie_secure", False), \
         patch("src.adapters.api.routers.auth_router.UserRepository") as MockRepo, \
         patch("src.adapters.api.routers.auth_router._verify_password", return_value=True), \
         patch("src.adapters.api.auth_utils.UserRepository") as MockUtilsRepo:
        repo_instance = MagicMock()
        repo_instance.get_by_email.return_value = _make_user()
        repo_instance.create_session.return_value = _make_session()
        MockRepo.return_value = repo_instance

        utils_repo_instance = MagicMock()
        utils_repo_instance.get_session.return_value = _make_session()
        utils_repo_instance.get_by_id.return_value = _make_user()
        MockUtilsRepo.return_value = utils_repo_instance

        login_resp = client.post("/auth/login", json={"email": "test@example.com", "password": "secret"})
        me_resp = client.get("/auth/me")

    assert login_resp.status_code == 200
    assert me_resp.status_code == 200
    assert me_resp.json()["email"] == "test@example.com"


# ── Logout ────────────────────────────────────────────────────────────────────

def test_logout_clears_session(client):
    with patch("src.adapters.api.routers.auth_router.UserRepository") as MockRepo:
        repo_instance = MagicMock()
        repo_instance.delete_session.return_value = True
        MockRepo.return_value = repo_instance

        resp = client.post("/auth/logout", headers={"x-session-token": "tok123"})

    assert resp.status_code == 200
    assert "Logged out" in resp.json()["message"]


def test_logout_via_cookie_without_header(client):
    with patch("src.adapters.api.routers.auth_router.UserRepository") as MockRepo:
        repo_instance = MagicMock()
        repo_instance.delete_session.return_value = True
        MockRepo.return_value = repo_instance

        client.cookies.set("nxs_session", "tok123")
        resp = client.post("/auth/logout")

    assert resp.status_code == 200
    repo_instance.delete_session.assert_called_once_with("tok123")


def test_logout_missing_token_returns_401(client):
    resp = client.post("/auth/logout")
    assert resp.status_code == 401


def test_logout_invalid_token_returns_401(client):
    with patch("src.adapters.api.routers.auth_router.UserRepository") as MockRepo:
        repo_instance = MagicMock()
        repo_instance.delete_session.return_value = False
        MockRepo.return_value = repo_instance

        resp = client.post("/auth/logout", headers={"x-session-token": "bad_token"})

    assert resp.status_code == 401


# ── Me (Depends(get_current_user) → auth_utils.get_optional_user) ─────────────

def test_me_returns_user_info(client):
    with patch("src.adapters.api.auth_utils.UserRepository") as MockRepo:
        repo_instance = MagicMock()
        repo_instance.get_session.return_value = _make_session()
        repo_instance.get_by_id.return_value = _make_user()
        MockRepo.return_value = repo_instance

        resp = client.get("/auth/me", headers={"x-session-token": "tok123"})

    assert resp.status_code == 200
    assert resp.json()["email"] == "test@example.com"
    assert resp.json()["tier"] == "free"


def test_me_via_cookie_without_header(client):
    with patch("src.adapters.api.auth_utils.UserRepository") as MockRepo:
        repo_instance = MagicMock()
        repo_instance.get_session.return_value = _make_session()
        repo_instance.get_by_id.return_value = _make_user()
        MockRepo.return_value = repo_instance

        client.cookies.set("nxs_session", "tok123")
        resp = client.get("/auth/me")

    assert resp.status_code == 200
    assert resp.json()["email"] == "test@example.com"


def test_me_missing_token_returns_401(client):
    resp = client.get("/auth/me")
    assert resp.status_code == 401


def test_me_invalid_token_returns_401(client):
    with patch("src.adapters.api.auth_utils.UserRepository") as MockRepo:
        repo_instance = MagicMock()
        repo_instance.get_session.return_value = None
        MockRepo.return_value = repo_instance

        resp = client.get("/auth/me", headers={"x-session-token": "invalid"})

    assert resp.status_code == 401


def test_me_expired_session_returns_401(client):
    with patch("src.adapters.api.auth_utils.UserRepository") as MockRepo:
        repo_instance = MagicMock()
        repo_instance.get_session.return_value = _expired_session()
        repo_instance.delete_session.return_value = True
        MockRepo.return_value = repo_instance

        resp = client.get("/auth/me", headers={"x-session-token": "tok_exp"})

    assert resp.status_code == 401


# ── Forgot / Reset Password ────────────────────────────────────────────────────

def test_forgot_password_existing_user_sends_email(client):
    with patch("src.adapters.api.routers.auth_router.UserRepository") as MockRepo, \
         patch("src.adapters.api.routers.auth_router.get_email_adapter") as mock_get_adapter:
        repo_instance = MagicMock()
        repo_instance.get_by_email.return_value = _make_user()
        MockRepo.return_value = repo_instance
        mock_adapter = MagicMock()
        mock_adapter.send_password_reset.return_value = True
        mock_get_adapter.return_value = mock_adapter

        resp = client.post("/auth/forgot-password", json={"email": "test@example.com"})

    assert resp.status_code == 200
    repo_instance.create_reset_token.assert_called_once()
    mock_adapter.send_password_reset.assert_called_once()


def test_forgot_password_unknown_email_returns_generic_message(client):
    with patch("src.adapters.api.routers.auth_router.UserRepository") as MockRepo, \
         patch("src.adapters.api.routers.auth_router.get_email_adapter") as mock_get_adapter:
        repo_instance = MagicMock()
        repo_instance.get_by_email.return_value = None
        MockRepo.return_value = repo_instance

        resp = client.post("/auth/forgot-password", json={"email": "ghost@example.com"})

    assert resp.status_code == 200
    repo_instance.create_reset_token.assert_not_called()
    mock_get_adapter.assert_not_called()


def test_forgot_password_inactive_user_no_email(client):
    with patch("src.adapters.api.routers.auth_router.UserRepository") as MockRepo, \
         patch("src.adapters.api.routers.auth_router.get_email_adapter") as mock_get_adapter:
        repo_instance = MagicMock()
        repo_instance.get_by_email.return_value = _make_user(is_active=False)
        MockRepo.return_value = repo_instance

        resp = client.post("/auth/forgot-password", json={"email": "test@example.com"})

    assert resp.status_code == 200
    repo_instance.create_reset_token.assert_not_called()
    mock_get_adapter.assert_not_called()


def test_reset_password_success(client):
    with patch("src.adapters.api.routers.auth_router.UserRepository") as MockRepo:
        repo_instance = MagicMock()
        repo_instance.get_reset_token.return_value = _make_reset_token()
        MockRepo.return_value = repo_instance

        resp = client.post("/auth/reset-password", json={"token": "reset_tok", "password": "newsecret123"})

    assert resp.status_code == 200
    repo_instance.update_password.assert_called_once()
    assert repo_instance.update_password.call_args[0][0] == 1
    repo_instance.mark_reset_token_used.assert_called_once_with("reset_tok")
    repo_instance.delete_sessions_for_user.assert_called_once_with(1)


def test_reset_password_invalid_token_returns_400(client):
    with patch("src.adapters.api.routers.auth_router.UserRepository") as MockRepo:
        repo_instance = MagicMock()
        repo_instance.get_reset_token.return_value = None
        MockRepo.return_value = repo_instance

        resp = client.post("/auth/reset-password", json={"token": "bogus", "password": "newsecret123"})

    assert resp.status_code == 400


def test_reset_password_expired_token_returns_400(client):
    with patch("src.adapters.api.routers.auth_router.UserRepository") as MockRepo:
        repo_instance = MagicMock()
        repo_instance.get_reset_token.return_value = _expired_reset_token()
        MockRepo.return_value = repo_instance

        resp = client.post("/auth/reset-password", json={"token": "reset_tok_exp", "password": "newsecret123"})

    assert resp.status_code == 400
    repo_instance.update_password.assert_not_called()


def test_reset_password_used_token_returns_400(client):
    with patch("src.adapters.api.routers.auth_router.UserRepository") as MockRepo:
        repo_instance = MagicMock()
        repo_instance.get_reset_token.return_value = _make_reset_token(used=True)
        MockRepo.return_value = repo_instance

        resp = client.post("/auth/reset-password", json={"token": "reset_tok", "password": "newsecret123"})

    assert resp.status_code == 400
    repo_instance.update_password.assert_not_called()


# ── E-posta doğrulama (v1.15) ──────────────────────────────────────────────────

def test_register_sends_verification_email(client):
    with patch("src.adapters.api.routers.auth_router.UserRepository") as MockRepo, \
         patch("src.adapters.api.routers.auth_router.get_email_adapter") as mock_get_adapter:
        repo_instance = MagicMock()
        repo_instance.get_by_email.return_value = None
        repo_instance.create_user.return_value = _make_user()
        repo_instance.create_session.return_value = _make_session()
        MockRepo.return_value = repo_instance
        mock_adapter = MagicMock()
        mock_adapter.send_verification.return_value = True
        mock_get_adapter.return_value = mock_adapter

        resp = client.post("/auth/register", json={"email": "test@example.com", "password": "secret123"})

    assert resp.status_code == 201
    repo_instance.create_verification_token.assert_called_once()
    mock_adapter.send_verification.assert_called_once()


def test_register_succeeds_even_if_verification_email_fails(client):
    """Doğrulama maili gönderimi patlarsa bile kayıt akışı BOZULMAMALI (best-effort)."""
    with patch("src.adapters.api.routers.auth_router.UserRepository") as MockRepo, \
         patch("src.adapters.api.routers.auth_router.get_email_adapter", side_effect=Exception("smtp down")):
        repo_instance = MagicMock()
        repo_instance.get_by_email.return_value = None
        repo_instance.create_user.return_value = _make_user()
        repo_instance.create_session.return_value = _make_session()
        MockRepo.return_value = repo_instance

        resp = client.post("/auth/register", json={"email": "test@example.com", "password": "secret123"})

    assert resp.status_code == 201


def test_me_includes_email_verified_flag(client):
    with patch("src.adapters.api.auth_utils.UserRepository") as MockRepo:
        repo_instance = MagicMock()
        repo_instance.get_session.return_value = _make_session()
        repo_instance.get_by_id.return_value = _make_user(email_verified=True)
        MockRepo.return_value = repo_instance

        resp = client.get("/auth/me", headers={"x-session-token": "tok123"})

    assert resp.status_code == 200
    assert resp.json()["email_verified"] is True


def test_me_reports_is_owner_and_effective_tier_for_owner(client):
    from src.domain.models.user import UserRole
    from src.adapters.api.auth_utils import get_optional_user
    owner = User(id=1, email="o@test.com", password_hash="h", tier=UserTier.FREE,
                 role=UserRole.OWNER, email_verified=False)
    app_client = client.app
    app_client.dependency_overrides[get_optional_user] = lambda: owner
    try:
        resp = client.get("/auth/me")
    finally:
        app_client.dependency_overrides.pop(get_optional_user, None)
    assert resp.status_code == 200
    data = resp.json()
    assert data["is_owner"] is True
    assert data["effective_tier"] == "enterprise"
    assert data["tier"] == "free"  # DB tier'ına dokunulmadı


def test_me_reports_is_owner_false_for_regular_user(client):
    from src.adapters.api.auth_utils import get_optional_user
    user = User(id=2, email="u@test.com", password_hash="h", tier=UserTier.PRO)
    app_client = client.app
    app_client.dependency_overrides[get_optional_user] = lambda: user
    try:
        resp = client.get("/auth/me")
    finally:
        app_client.dependency_overrides.pop(get_optional_user, None)
    data = resp.json()
    assert data["is_owner"] is False
    assert data["effective_tier"] == "pro"


def test_resend_verification_requires_auth(client):
    resp = client.post("/auth/resend-verification", json={})
    assert resp.status_code == 401


def test_resend_verification_sends_email_when_unverified(client):
    with patch("src.adapters.api.auth_utils.UserRepository") as MockUtilsRepo, \
         patch("src.adapters.api.routers.auth_router.UserRepository") as MockRepo, \
         patch("src.adapters.api.routers.auth_router.get_email_adapter") as mock_get_adapter:
        utils_repo = MagicMock()
        utils_repo.get_session.return_value = _make_session()
        utils_repo.get_by_id.return_value = _make_user(email_verified=False)
        MockUtilsRepo.return_value = utils_repo

        repo_instance = MagicMock()
        MockRepo.return_value = repo_instance
        mock_adapter = MagicMock()
        mock_adapter.send_verification.return_value = True
        mock_get_adapter.return_value = mock_adapter

        resp = client.post("/auth/resend-verification", json={}, headers={"x-session-token": "tok123"})

    assert resp.status_code == 200
    assert resp.json()["message"] == "Verification email sent"
    repo_instance.create_verification_token.assert_called_once()
    mock_adapter.send_verification.assert_called_once()


def test_resend_verification_noop_when_already_verified(client):
    with patch("src.adapters.api.auth_utils.UserRepository") as MockUtilsRepo, \
         patch("src.adapters.api.routers.auth_router.get_email_adapter") as mock_get_adapter:
        utils_repo = MagicMock()
        utils_repo.get_session.return_value = _make_session()
        utils_repo.get_by_id.return_value = _make_user(email_verified=True)
        MockUtilsRepo.return_value = utils_repo

        resp = client.post("/auth/resend-verification", json={}, headers={"x-session-token": "tok123"})

    assert resp.status_code == 200
    assert resp.json()["message"] == "Email already verified"
    mock_get_adapter.assert_not_called()


def test_verify_email_success(client):
    with patch("src.adapters.api.routers.auth_router.UserRepository") as MockRepo:
        repo_instance = MagicMock()
        repo_instance.get_verification_token.return_value = _make_verification_token()
        MockRepo.return_value = repo_instance

        resp = client.post("/auth/verify-email", json={"token": "verify_tok"})

    assert resp.status_code == 200
    repo_instance.mark_email_verified.assert_called_once_with(1)
    repo_instance.mark_verification_token_used.assert_called_once_with("verify_tok")


def test_verify_email_invalid_token_returns_400(client):
    with patch("src.adapters.api.routers.auth_router.UserRepository") as MockRepo:
        repo_instance = MagicMock()
        repo_instance.get_verification_token.return_value = None
        MockRepo.return_value = repo_instance

        resp = client.post("/auth/verify-email", json={"token": "bogus"})

    assert resp.status_code == 400


def test_verify_email_expired_token_returns_400(client):
    with patch("src.adapters.api.routers.auth_router.UserRepository") as MockRepo:
        repo_instance = MagicMock()
        repo_instance.get_verification_token.return_value = _expired_verification_token()
        MockRepo.return_value = repo_instance

        resp = client.post("/auth/verify-email", json={"token": "verify_tok_exp"})

    assert resp.status_code == 400
    repo_instance.mark_email_verified.assert_not_called()


def test_verify_email_used_token_returns_400(client):
    with patch("src.adapters.api.routers.auth_router.UserRepository") as MockRepo:
        repo_instance = MagicMock()
        repo_instance.get_verification_token.return_value = _make_verification_token(used=True)
        MockRepo.return_value = repo_instance

        resp = client.post("/auth/verify-email", json={"token": "verify_tok"})

    assert resp.status_code == 400
    repo_instance.mark_email_verified.assert_not_called()


# ── Parola ve isim değiştirme (hesap sayfası) ─────────────────────────────────

@pytest.fixture
def signed_in(client):
    """Oturumu açık istemci + auth_router'ın gördüğü sahte repo."""
    with patch("src.adapters.api.routers.auth_router.UserRepository") as MockRepo, \
         patch("src.adapters.api.auth_utils.UserRepository") as MockUtilsRepo:
        MockUtilsRepo.return_value.get_session.return_value = _make_session()
        MockUtilsRepo.return_value.get_by_id.return_value = _make_user()
        yield client, MockRepo.return_value


_SESSION = {"X-Session-Token": "tok123"}
_CHANGE = {"current_password": "eski-parola", "new_password": "yeni-parola"}


def test_change_password_requires_login(client):
    assert client.post("/auth/change-password", json=_CHANGE).status_code == 401


def test_change_password_drops_old_sessions_and_api_key_then_reopens_this_device(signed_in):
    client, repo = signed_in
    with patch("src.adapters.api.routers.auth_router._verify_password", return_value=True):
        resp = client.post("/auth/change-password", json=_CHANGE, headers=_SESSION)

    assert resp.status_code == 200
    user_id, stored = repo.update_password.call_args[0]
    assert user_id == 1 and stored != "yeni-parola"
    repo.set_api_key.assert_called_once_with(1, None)
    repo.revoke_reset_tokens.assert_called_once_with(1)
    # Sıra önemli: yeni oturum, eskiler silindikten SONRA açılmalı; yoksa bu cihaz da düşer.
    steps = [c[0] for c in repo.method_calls if c[0] in ("delete_sessions_for_user", "create_session")]
    assert steps == ["delete_sessions_for_user", "create_session"]
    new_token = repo.create_session.call_args[0][0].token
    assert f"nxs_session={new_token}" in resp.headers["set-cookie"]


def test_change_password_wrong_current_password_changes_nothing_and_is_logged(signed_in):
    client, repo = signed_in
    with patch("src.adapters.api.routers.auth_router._verify_password", return_value=False), \
         patch("src.adapters.api.routers.auth_router.record_security_event") as rec:
        resp = client.post("/auth/change-password", json=_CHANGE, headers=_SESSION)

    assert resp.status_code == 401
    repo.update_password.assert_not_called()
    repo.delete_sessions_for_user.assert_not_called()
    assert rec.call_args.args[3] == "password_change_failed"


def test_change_password_rejects_short_new_password(signed_in):
    client, repo = signed_in
    resp = client.post("/auth/change-password", headers=_SESSION,
                       json={"current_password": "eski-parola", "new_password": "kisa"})
    assert resp.status_code == 422
    repo.update_password.assert_not_called()


def test_update_name_trims_and_returns_user(signed_in):
    client, repo = signed_in
    resp = client.patch("/auth/me", json={"name": "  Ayşe Yılmaz "}, headers=_SESSION)

    assert resp.status_code == 200
    assert resp.json()["name"] == "Ayşe Yılmaz"
    repo.update_name.assert_called_once_with(1, "Ayşe Yılmaz")


def test_update_name_requires_login_and_fits_column(client, signed_in):
    assert client.patch("/auth/me", json={"name": "x"}).status_code == 401
    assert client.patch("/auth/me", json={"name": "x" * 256}, headers=_SESSION).status_code == 422
