"""Newsletter abonelik endpoint'leri (/subscriptions).

Yetki modeli (12 Eylül 2026 güvenlik turu — önceden kayıt VE iptal tamamen
kimliksizdi; canlıda üçüncü bir kişi site sahibinin adresine abonelik açıp
bunu "zafiyet raporu" olarak mail attı):

    POST /              → X-API-Key VEYA e-postası body'dekiyle eşleşen ve
                          e-postası DOĞRULANMIŞ oturum (owner doğrulamadan muaf,
                          diğer doğrulama kapılarıyla tutarlı). Doğrulama şartı
                          çift-onay (double opt-in) yerine geçer: kurbanın
                          adresiyle hesap açıp günlük digest spam'i başlatmak
                          mümkün olmasın.
    DELETE /{email}     → X-API-Key VEYA e-postası eşleşen oturum.
    GET /unsubscribe    → mail linki: email + HMAC imzalı token
                          (bkz. adapters/api/subscription_tokens.py).
    GET/PATCH /{email}  → X-API-Key (admin, değişmedi).

Tek çağıran frontend hesap sayfası (kendi oturumu, kendi e-postası) — anonim
bir abonelik formu hiç yoktu, public olması sadece bir ihmaldi.
"""

import logging
from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, EmailStr, Field
from typing import Annotated, List, Optional
from sqlalchemy.orm import Session
from src.infrastructure.config.database import SessionLocal, get_db
from src.adapters.api.security_audit import record_security_event
from src.domain.models.security_event import EventCategory, EventType
from src.adapters.repositories.subscriber_repository import SubscriberRepository
from src.adapters.repositories.user_repository import UserRepository
from src.adapters.notifications.email_adapter import get_email_adapter
from src.domain.models.subscriber import Subscriber
from src.domain.models.user import UserTier, tier_at_least
from src.adapters.api.auth import api_key_matches, verify_api_key
from src.adapters.api.auth_utils import get_optional_user, has_owner_role, user_effective_tier
from src.adapters.api.limiter import limiter
from src.adapters.api.subscription_tokens import verify_unsubscribe_token
from src.domain.models.user import User

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/subscriptions", tags=["Subscriptions"])

_UNSUBSCRIBE_CONFIRM_HTML = {
    "TR": ("Aboneliğiniz iptal edildi", "Artık NexStream'den e-posta almayacaksınız."),
    "EN": ("You've been unsubscribed", "You will no longer receive emails from NexStream."),
}
_UNSUBSCRIBE_NOTFOUND_HTML = {
    "TR": ("Abone bulunamadı", "Bu e-posta adresi için aktif bir abonelik bulunamadı."),
    "EN": ("Subscriber not found", "No active subscription was found for this email address."),
}


def _confirmation_page(title: str, body: str) -> str:
    return f"""<html><body style='font-family:sans-serif;max-width:480px;margin:80px auto;text-align:center'>
<h2 style='color:#1a1a1a'>{title}</h2>
<p style='color:#666'>{body}</p>
</body></html>"""


# Sınırsız liste günlük bülten eşleştirmesini (API süreci içinde) dakikalarca kilitleyebilirdi.
PreferenceList = Annotated[List[Annotated[str, Field(max_length=64)]], Field(max_length=50)]


class SubscribeRequest(BaseModel):
    email: EmailStr
    keywords: PreferenceList = []
    preferred_sources: PreferenceList = []
    preferred_topics: PreferenceList = []
    language: str = Field("TR", max_length=10)
    frequency: str = "daily"


class PreferencesUpdateRequest(BaseModel):
    keywords: Optional[PreferenceList] = None
    preferred_sources: Optional[PreferenceList] = None
    preferred_topics: Optional[PreferenceList] = None
    language: Optional[str] = Field(None, max_length=10)
    frequency: Optional[str] = None


def _get_repo() -> SubscriberRepository:
    db = SessionLocal()
    try:
        yield SubscriberRepository(db)
    finally:
        db.close()


def _get_user_repo() -> UserRepository:
    db = SessionLocal()
    try:
        yield UserRepository(db)
    finally:
        db.close()


def _assert_may_manage(email: str, x_api_key: Optional[str], user: Optional[User], require_verified: bool) -> None:
    """Bu e-postanın aboneliğini yönetme yetkisi: paylaşımlı anahtar VEYA adresin sahibi.

    401 = kimlik yok, 403 = kimlik var ama bu adres senin değil (ya da adres
    henüz doğrulanmamış). E-posta karşılaştırması lowercase — kayıt normalize
    ediyor ama eski kullanıcı satırları karışık harfli olabilir.
    """
    if api_key_matches(x_api_key):
        return
    if user is None:
        raise HTTPException(status_code=401, detail="Authentication required")
    if (user.email or "").strip().lower() != email.strip().lower():
        raise HTTPException(status_code=403, detail="Sadece kendi e-posta adresinizin aboneliğini yönetebilirsiniz. / You can only manage your own subscription.")
    if require_verified and not user.email_verified and not has_owner_role(user):
        raise HTTPException(
            status_code=403,
            detail="Bültene abone olmadan önce e-posta adresinizi doğrulayın. / Please verify your email address before subscribing.",
        )


def _assert_instant_allowed(email: str, frequency: str, users: UserRepository) -> None:
    """Anlık (instant) keyword alert Pro+ özelliğidir.

    Subscriber e-posta bazlı ve User hesabından bağımsız tasarlandığı için
    (bkz. CLAUDE.md) yetki kontrolü aynı e-postayla kayıtlı bir User'ın
    tier'ına bakarak yapılır — kayıtsız/Free e-postalar instant isteyemez.
    """
    if frequency != "instant":
        return
    user = users.get_by_email(email)
    if not user or not tier_at_least(user_effective_tier(user), UserTier.PRO):
        raise HTTPException(
            status_code=403,
            detail="Anlık uyarılar Pro plan gerektirir — bu e-postayla kayıtlı bir Pro/Kurumsal hesap gerekli. "
                   "/ Instant alerts require a Pro plan registered with this email.",
        )


@router.post("/", status_code=status.HTTP_201_CREATED)
@limiter.limit("10/minute")
def subscribe(
    request: Request,
    req: SubscribeRequest,
    repo: SubscriberRepository = Depends(_get_repo),
    users: UserRepository = Depends(_get_user_repo),
    x_api_key: Optional[str] = Header(None),
    user: Optional[User] = Depends(get_optional_user),
):
    _assert_may_manage(req.email, x_api_key, user, require_verified=True)
    if req.frequency not in ("daily", "instant", "never"):
        raise HTTPException(status_code=400, detail="frequency must be daily, instant or never")
    _assert_instant_allowed(req.email, req.frequency, users)

    sub = Subscriber(
        email=req.email,
        keywords=[k.strip() for k in req.keywords if k.strip()],
        preferred_sources=req.preferred_sources,
        preferred_topics=req.preferred_topics,
        language=req.language,
        frequency=req.frequency,
    )
    previous = repo.get_by_email(sub.email)
    saved = repo.save_subscriber(sub)
    # Hoş geldin maili yalnız yeni/geri dönen aboneye; tercih güncellemesinde değil.
    if sub.frequency != "never" and not (previous and previous.is_active and previous.frequency != "never"):
        try:
            get_email_adapter().send_welcome(req.email, req.language)
        except Exception as e:
            logger.warning("Welcome email gönderilemedi: %s", e)
        logger.info("Yeni abone: %s", req.email)
    return {"email": saved.email, "frequency": saved.frequency, "active": saved.is_active}


@router.get("/unsubscribe", response_class=HTMLResponse)
@limiter.limit("20/minute")
def unsubscribe_via_link(
    request: Request,
    email: str,
    token: Optional[str] = None,
    lang: str = "TR",
    repo: SubscriberRepository = Depends(_get_repo),
    db: Session = Depends(get_db),
):
    """E-postadaki tıklanabilir 'aboneliği iptal et' linkinin hedefi — tarayıcıda
    açılan basit bir onay sayfası döner (JSON değil, çünkü doğrudan e-posta
    istemcisinden/tarayıcıdan tıklanır). Bu route `/{email}` parametreli
    route'lardan ÖNCE tanımlanmalı, yoksa "unsubscribe" bir e-posta adresi
    sanılıp oraya yönlenir.

    `token` e-postaya bağlı HMAC imzası — yoksa/yanlışsa DB'ye hiç dokunulmaz ve
    "bulunamadı" sayfası gösterilir (adresin abone olup olmadığı da sızmaz)."""
    valid = verify_unsubscribe_token(email, token)
    if not valid:
        # Sahte/eksik imzalı link = probe sinyali. Başarılı iptal gürültü, kaydedilmez.
        record_security_event(db, request, EventCategory.ABUSE, EventType.UNSUBSCRIBE_TOKEN_INVALID, email=email)
    ok = valid and repo.deactivate(email)
    title, body = (_UNSUBSCRIBE_CONFIRM_HTML if ok else _UNSUBSCRIBE_NOTFOUND_HTML).get(
        lang, _UNSUBSCRIBE_CONFIRM_HTML["TR"] if ok else _UNSUBSCRIBE_NOTFOUND_HTML["TR"]
    )
    if ok:
        logger.info("Abonelik iptal edildi (link): %s", email)
    return _confirmation_page(title, body)


@router.delete("/{email}", status_code=status.HTTP_200_OK)
@limiter.limit("20/minute")
def unsubscribe(
    request: Request,
    email: str,
    repo: SubscriberRepository = Depends(_get_repo),
    x_api_key: Optional[str] = Header(None),
    user: Optional[User] = Depends(get_optional_user),
):
    _assert_may_manage(email, x_api_key, user, require_verified=False)
    ok = repo.deactivate(email)
    if not ok:
        raise HTTPException(status_code=404, detail="Subscriber not found")
    logger.info("Abonelik iptal edildi: %s", email)
    return {"message": "Unsubscribed successfully", "email": email}


@router.patch("/{email}", dependencies=[Depends(verify_api_key)])
def update_preferences(
    email: str,
    req: PreferencesUpdateRequest,
    repo: SubscriberRepository = Depends(_get_repo),
    users: UserRepository = Depends(_get_user_repo),
):
    sub = repo.get_by_email(email)
    if not sub or not sub.is_active:
        raise HTTPException(status_code=404, detail="Active subscriber not found")

    if req.keywords is not None:
        sub.keywords = [k.strip() for k in req.keywords if k.strip()]
    if req.preferred_sources is not None:
        sub.preferred_sources = req.preferred_sources
    if req.preferred_topics is not None:
        sub.preferred_topics = req.preferred_topics
    if req.language is not None:
        sub.language = req.language
    if req.frequency is not None:
        if req.frequency not in ("daily", "instant", "never"):
            raise HTTPException(status_code=400, detail="frequency must be daily, instant or never")
        _assert_instant_allowed(email, req.frequency, users)
        sub.frequency = req.frequency

    repo.update_subscriber(sub)
    return {"email": sub.email, "updated": True}


@router.get("/{email}", dependencies=[Depends(verify_api_key)])
def get_subscription(email: str, repo: SubscriberRepository = Depends(_get_repo)):
    sub = repo.get_by_email(email)
    if not sub:
        raise HTTPException(status_code=404, detail="Subscriber not found")
    return {
        "email": sub.email,
        "keywords": sub.keywords,
        "preferred_sources": sub.preferred_sources,
        "preferred_topics": sub.preferred_topics,
        "language": sub.language,
        "frequency": sub.frequency,
        "is_active": sub.is_active,
    }
