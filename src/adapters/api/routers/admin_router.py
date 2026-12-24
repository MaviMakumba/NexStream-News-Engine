"""Admin endpoint'leri (/admin) — kullanım istatistikleri, kullanıcı/rol yönetimi + sponsor CRUD.

Yetkilendirme (v1.13, iki seviyeli; rol değiştirme v2.1'de kademeliye geçti):
    require_moderator — router genelinde: hem GÖRÜNTÜLEME (kullanım/kullanıcı/
        sponsor listeleri) hem de rol değiştirme (`PATCH /users/{id}/role`)
        için giriş kapısı. X-API-Key VEYA moderator/admin/owner rolündeki
        kullanıcı oturumu. Rol değiştirmede asıl yetki sınırlaması route
        düzeyinde DEĞİL, handler içindeki rank-comparison (`role_at_least`)
        mantığıyla uygulanır — bkz. `update_user_role` docstring'i.
    require_admin — YAZMA işlemleri (sponsor CRUD) route düzeyinde ayrıca
        ister. X-API-Key VEYA role="admin" (veya ADMIN_EMAILS'teki).
    require_owner — manuel tier verme (`PATCH /users/{id}/tier`, v2.1 sonrası)
        route düzeyinde ister. X-API-Key VEYA role="owner" (veya
        OWNER_EMAILS'teki) — admin YETMEZ, kurucuya özel.

Sponsor yönetimi kasıtlı olarak basit tutuldu (tek tablo, soft-delete):
silme yerine `is_active=false` yazılır ki geçmiş kampanyalar raporlanabilsin.
"""

import logging
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.orm import Session

from src.adapters.api.auth_utils import require_admin, require_moderator, require_owner, get_current_user, get_optional_user, effective_role, has_owner_role
from src.adapters.repositories.user_repository import UserRepository
from src.adapters.repositories.security_event_repository import SecurityEventRepository
from src.adapters.api.security_audit import record_security_event
from src.domain.models.security_event import EventCategory, EventType
from src.adapters.repositories.orm_models import SponsorORM, ContactMessageORM
from src.domain.models.sponsor import Sponsor
from src.domain.models.user import User, UserRole, UserTier, role_at_least
from src.infrastructure.config.database import get_db

logger = logging.getLogger(__name__)
# include_in_schema=False: /docs kimlik doğrulaması gerektirmeden herkese açık
# (bkz. main.py — self-serve /api/v1 geliştirici portalı için bilinçli).
# Admin uçları çağrı anında require_moderator/require_admin/require_owner ile
# zaten korunuyor (bu satırdaki dependency DEĞİŞMEDİ) — bu sadece anonim bir
# ziyaretçinin Swagger UI'da tüm admin path+schema yüzeyini (rol/tier
# değiştirme, sponsor CRUD) görüp "Try it out" ile keşfetmesini engelliyor
# (1 Eyl 2026, kullanıcı bulgusu).
router = APIRouter(prefix="/admin", tags=["Admin"], dependencies=[Depends(require_moderator)], include_in_schema=False)


# ── Kullanım istatistikleri ────────────────────────────────────────────────────

@router.get("/usage")
def get_usage_stats(
    user_id: Optional[int] = Query(None),
    days: int = Query(30, ge=1, le=365),
    db: Session = Depends(get_db),
):
    """Endpoint bazında istek sayısı/ortalama gecikme — opsiyonel kullanıcı filtresi."""
    repo = UserRepository(db)
    return repo.get_usage_stats(user_id=user_id, days=days)


# ── Müşteri/kullanıcı listesi ───────────────────────────────────────────────────

@router.get("/users")
def list_users(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    tier: Optional[str] = Query(None),
    db: Session = Depends(get_db),
):
    """Kayıtlı tüm kullanıcılar — tier, aktiflik ve gerçek ödeme durumu.

    `is_paying`, `stripe_customer_id`'nin dolu olup olmadığından türetilir:
    BILLING_DEV_MODE'daki tek-tık tier yükseltmeleri bu alanı hiç YAZMAZ
    (bkz. billing_router.py), sadece gerçek Stripe checkout/webhook yazar —
    yani bu alan "dev-mode'da yükseltilmiş" ile "gerçekten ödeyen" ayrımını verir.

    `email_verified` bilinçli olarak `is_active`'ten AYRI alan (18 Ağu 2026) —
    hesabın devre dışı bırakılmış olması ile e-posta doğrulanmamış olması
    bağımsız eksenler, admin tablosunda tek bir "durum" rozetine sıkıştırılmaz.
    """
    repo = UserRepository(db)
    users = repo.list_users(limit=limit, offset=offset, tier=tier)
    return {
        "total": repo.count_users(tier=tier),
        "items": [
            {
                "id": u.id,
                "email": u.email,
                "name": u.name,
                "tier": u.tier.value if hasattr(u.tier, "value") else u.tier,
                "is_active": u.is_active,
                "email_verified": u.email_verified,
                "role": effective_role(u),
                "is_paying": bool(u.stripe_customer_id),
                "created_at": u.created_at,
            }
            for u in users
        ],
    }


class RoleUpdateRequest(BaseModel):
    role: str


_ASSIGNABLE_ROLES = (UserRole.USER.value, UserRole.MODERATOR.value, UserRole.ADMIN.value)


@router.patch("/users/{user_id}/role")
def update_user_role(
    request: Request,
    user_id: int,
    req: RoleUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Başka bir kullanıcının rolünü değiştirir — kademeli yetki (v2.1).

    Kurallar: (1) owner rolü asla atanamaz — tek kaynak OWNER_EMAILS env;
    (2) kimse kendi rolünü kendisi değiştiremez; (3) hedefin mevcut rolü
    istek sahibinden KESİNLİKLE düşük olmalı (eşit/üst roldekine dokunulamaz);
    (4) atanacak yeni rol istek sahibinin rolünü AŞAMAZ. Owner herkesi
    yönetir, kendisine kimse dokunamaz (rank'i herkesten yüksek olduğu için
    kural 3 otomatik sağlanır).
    """
    if req.role not in _ASSIGNABLE_ROLES:
        raise HTTPException(status_code=400, detail="role must be user, moderator or admin")
    if user_id == current_user.id:
        raise HTTPException(status_code=400, detail="Kendi rolünüzü kendiniz değiştiremezsiniz.")

    repo = UserRepository(db)
    target = repo.get_by_id(user_id)
    if not target:
        raise HTTPException(status_code=404, detail="User not found")

    actor_role = effective_role(current_user)
    target_role = effective_role(target)
    # Hedefin rolü actor'dan KESİNLİKLE düşük olmalı — role_at_least(target, actor)
    # true ise hedef actor'a eşit/üst demektir, izin verilmez.
    if role_at_least(target_role, actor_role):
        raise HTTPException(status_code=403, detail="Bu kullanıcının rolünü değiştirme yetkiniz yok")
    # Atanacak rol actor'un rolünü aşamaz — role_at_least(actor, new_role) false ise reddedilir.
    if not role_at_least(actor_role, req.role):
        raise HTTPException(status_code=403, detail="Bu kullanıcının rolünü değiştirme yetkiniz yok")

    if not repo.update_role(user_id, req.role):
        raise HTTPException(status_code=404, detail="User not found")
    logger.info("Rol değişti: user_id=%s → %s (işlemi yapan: %s)", user_id, req.role, current_user.email)
    record_security_event(db, request, EventCategory.ADMIN, EventType.ROLE_CHANGED,
                          email=target.email, user_id=user_id,
                          detail=f"{target_role} -> {req.role} by {current_user.email}")
    return {"id": user_id, "role": req.role}


# ── Kullanıcı banlama / aktifleştirme (v2.2) ────────────────────────────────
# Kullanıcı 19 Ağu 2026'da sordu: admin panelinde "Aktif/Pasif" rozeti vardı
# ama hiçbir endpoint bunu False yapamıyordu — `is_active` + login guard'ı
# hazırdı, sadece tetikleyici eksikti (bkz. CLAUDE.md YOL HARİTASI madde 14).
# Yetki deseni `update_user_role` ile birebir aynı (kademeli: hedefin rolü
# actor'dan KESİNLİKLE düşük olmalı); owner hiçbir şekilde hedef olamaz.
# `actor` Optional (get_optional_user) — `update_user_tier` ile aynı gerekçe:
# X-API-Key `get_current_user`'a hiç çözülmez (sadece session/X-User-Key
# tanır), zorunlu tutulursa makine-makine erişimi 401 alır (19 Ağu 2026'da
# canlı testte yakalandı — router-level require_moderator X-API-Key'i kabul
# ediyordu ama handler içindeki get_current_user reddediyordu).

class ActiveUpdateRequest(BaseModel):
    is_active: bool


@router.patch("/users/{user_id}/active")
def update_user_active(
    request: Request,
    user_id: int,
    req: ActiveUpdateRequest,
    actor: Optional[User] = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    """Kullanıcıyı banlar (`is_active=false`) veya yeniden aktifleştirir.

    Banlarken kullanıcının TÜM aktif oturumları da düşürülür — irreversible
    bir eylem çalınmış/açık bir oturumla atlatılabilir olmasın (hesap silmedeki
    aynı gerekçe). Yeniden aktifleştirmede oturumlara dokunulmaz.

    `actor is None` → X-API-Key ile geldi (router-level require_moderator zaten
    doğruladı) — rank-comparison/self-check atlanır, paylaşımlı anahtar en
    yüksek yetkili kabul edilir (owner koruması hariç, o HER durumda geçerli).
    """
    # Self-check DB'ye hiç dokunmadan erken döner (update_user_role ile aynı özen).
    if actor is not None and user_id == actor.id:
        raise HTTPException(status_code=400, detail="Kendinizi banlayamazsınız.")

    repo = UserRepository(db)
    target = repo.get_by_id(user_id)
    if not target:
        raise HTTPException(status_code=404, detail="User not found")
    if has_owner_role(target):
        raise HTTPException(status_code=403, detail="Owner hesapları banlanamaz.")

    if actor is not None:
        actor_role = effective_role(actor)
        target_role = effective_role(target)
        if role_at_least(target_role, actor_role):
            raise HTTPException(status_code=403, detail="Bu kullanıcıyı banlama yetkiniz yok")

    if not repo.set_active(user_id, req.is_active):
        raise HTTPException(status_code=404, detail="User not found")
    if not req.is_active:
        repo.delete_sessions_for_user(user_id)
        repo.set_api_key(user_id, None)
    record_security_event(
        db, request, EventCategory.ADMIN,
        EventType.USER_UNBANNED if req.is_active else EventType.USER_BANNED,
        email=target.email, user_id=user_id, detail=f"by {actor.email if actor else 'X-API-Key'}",
    )

    logger.info(
        "Kullanıcı durumu değişti: user_id=%s → is_active=%s (işlemi yapan: %s)",
        user_id, req.is_active, actor.email if actor else "X-API-Key",
    )
    return {"id": user_id, "is_active": req.is_active}


# ── Manuel tier verme (owner-only) ───────────────────────────────────────────────

class TierUpdateRequest(BaseModel):
    tier: str


_ASSIGNABLE_TIERS = (UserTier.FREE.value, UserTier.PRO.value, UserTier.ENTERPRISE.value)


@router.patch("/users/{user_id}/tier", dependencies=[Depends(require_owner)])
def update_user_tier(
    request: Request,
    user_id: int,
    req: TierUpdateRequest,
    db: Session = Depends(get_db),
    actor: Optional[User] = Depends(get_optional_user),
):
    """Kurucunun ödeme almadan bir kullanıcıya (kendisi dahil) Pro/Kurumsal
    verebilmesi için — role değiştirmenin aksine kendine uygulamak YASAK
    DEĞİL (owner zaten effective_tier ile enterprise muamelesi görüyor, bu
    sadece kayıt tutarlılığı).

    `stripe_customer_id` KASITLI gönderilmez — BILLING_DEV_MODE'daki tek-tık
    yükseltmelerle aynı yol (bkz. billing_router.py), `is_paying` alanı
    (admin listesinde) bu yüzden "gerçek ödeme" ile karışmaz.
    """
    if req.tier not in _ASSIGNABLE_TIERS:
        raise HTTPException(status_code=400, detail="tier must be free, pro or enterprise")

    repo = UserRepository(db)
    target = repo.get_by_id(user_id)
    if not target:
        raise HTTPException(status_code=404, detail="User not found")

    repo.update_tier(user_id, req.tier)
    record_security_event(db, request, EventCategory.ADMIN, EventType.TIER_CHANGED,
                          email=target.email, user_id=user_id,
                          detail=f"{target.tier} -> {req.tier} by {actor.email if actor else 'X-API-Key'}")
    logger.info(
        "Manuel tier verildi: user_id=%s → %s (işlemi yapan: %s)",
        user_id, req.tier, actor.email if actor else "X-API-Key",
    )
    return {"id": user_id, "tier": req.tier}


# ── Sponsor CRUD ───────────────────────────────────────────────────────────────

class SponsorRequest(BaseModel):
    name: str
    url: str
    message: str
    active_from: datetime
    active_until: datetime


def _to_dict(orm: SponsorORM) -> dict:
    return {
        "id": orm.id,
        "name": orm.name,
        "url": orm.url,
        "message": orm.message,
        "active_from": orm.active_from,
        "active_until": orm.active_until,
        "is_active": orm.is_active,
    }


@router.get("/sponsors")
def list_sponsors(db: Session = Depends(get_db)):
    rows = db.query(SponsorORM).order_by(text("active_from DESC")).all()
    return [_to_dict(r) for r in rows]


def _deactivate_all_active_sponsors(db: Session) -> None:
    """Tek "güncel sponsor" değişmezini korur (newsletter footer'ı ve admin
    panelindeki "aktif sponsor" kartı ikisi de tekil bir kayıt bekler) — yoksa
    birden fazla is_active=true kayıt oluşur ve arayüz sadece ilkini gösterip
    diğerlerini sessizce gizler."""
    db.query(SponsorORM).filter(SponsorORM.is_active.is_(True)).update({"is_active": False})


def _audit_sponsor(db: Session, request: Request, actor: Optional[User], verb: str, sponsor_id) -> None:
    """Sponsor değişikliği = sitede herkese görünen içerik + kalıcı silme geri alınamaz → iz bırak.
    Aktör X-API-Key ile geldiyse kullanıcı yok, detail'de 'api_key' yazar."""
    who = actor.email if actor else "api_key"
    record_security_event(db, request, EventCategory.ADMIN, EventType.ADMIN_DATA_CHANGED,
                          user_id=actor.id if actor else None,
                          detail=f"sponsor:{verb} id={sponsor_id} by={who}")


@router.post("/sponsors", status_code=201, dependencies=[Depends(require_admin)])
def create_sponsor(request: Request, req: SponsorRequest, db: Session = Depends(get_db),
                   actor: Optional[User] = Depends(get_optional_user)):
    _deactivate_all_active_sponsors(db)
    orm = SponsorORM(
        name=req.name,
        url=req.url,
        message=req.message,
        active_from=req.active_from,
        active_until=req.active_until,
        is_active=True,
    )
    db.add(orm)
    db.commit()
    db.refresh(orm)
    logger.info("Yeni sponsor: %s", req.name)
    _audit_sponsor(db, request, actor, "create", getattr(orm, "id", None))
    # Yanıt req'ten kurulur: testlerdeki mock session'larda ORM lazy-load tetiklenmesin
    return {
        "id": getattr(orm, "id", None),
        "name": req.name,
        "url": req.url,
        "message": req.message,
        "active_from": req.active_from,
        "active_until": req.active_until,
        "is_active": True,
    }


@router.patch("/sponsors/{sponsor_id}", dependencies=[Depends(require_admin)])
def update_sponsor(request: Request, sponsor_id: int, req: SponsorRequest, db: Session = Depends(get_db),
                   actor: Optional[User] = Depends(get_optional_user)):
    orm = db.get(SponsorORM, sponsor_id)
    if not orm:
        raise HTTPException(status_code=404, detail="Sponsor not found")
    orm.name = req.name
    orm.url = req.url
    orm.message = req.message
    orm.active_from = req.active_from
    orm.active_until = req.active_until
    db.commit()
    _audit_sponsor(db, request, actor, "update", sponsor_id)
    return _to_dict(orm)


@router.delete("/sponsors/{sponsor_id}", dependencies=[Depends(require_admin)])
def deactivate_sponsor(request: Request, sponsor_id: int, db: Session = Depends(get_db),
                       actor: Optional[User] = Depends(get_optional_user)):
    """Soft-delete: kayıt silinmez, sadece pasife alınır."""
    orm = db.get(SponsorORM, sponsor_id)
    if not orm:
        raise HTTPException(status_code=404, detail="Sponsor not found")
    orm.is_active = False
    db.commit()
    _audit_sponsor(db, request, actor, "deactivate", sponsor_id)
    return {"id": sponsor_id, "is_active": False}


@router.delete("/sponsors/{sponsor_id}/permanent", dependencies=[Depends(require_admin)])
def delete_sponsor_permanently(request: Request, sponsor_id: int, db: Session = Depends(get_db),
                               actor: Optional[User] = Depends(get_optional_user)):
    """Kaydı kalıcı olarak siler — geri alınamaz. Süresi dolmuş/pasif eski
    kayıtları listeden tamamen temizlemek için (soft-delete'in aksine)."""
    orm = db.get(SponsorORM, sponsor_id)
    if not orm:
        raise HTTPException(status_code=404, detail="Sponsor not found")
    db.delete(orm)
    db.commit()
    _audit_sponsor(db, request, actor, "delete", sponsor_id)
    return {"id": sponsor_id, "deleted": True}


@router.post("/sponsors/{sponsor_id}/activate", dependencies=[Depends(require_admin)])
def activate_sponsor(request: Request, sponsor_id: int, db: Session = Depends(get_db),
                     actor: Optional[User] = Depends(get_optional_user)):
    """Süresi geçmemiş pasif bir sponsoru yeniden aktifleştirir — diğer
    aktif sponsor(lar) otomatik pasife alınır (tek güncel sponsor kuralı)."""
    orm = db.get(SponsorORM, sponsor_id)
    if not orm:
        raise HTTPException(status_code=404, detail="Sponsor not found")
    _deactivate_all_active_sponsors(db)
    orm.is_active = True
    db.commit()
    _audit_sponsor(db, request, actor, "activate", sponsor_id)
    return _to_dict(orm)


def get_active_sponsor(db: Session) -> Optional[Sponsor]:
    """Şu an yayında olan sponsoru döner (newsletter footer'ında kullanılır)."""
    now = datetime.now(timezone.utc)
    orm = (
        db.query(SponsorORM)
        .filter(
            SponsorORM.is_active.is_(True),
            SponsorORM.active_from <= now,
            SponsorORM.active_until >= now,
        )
        .first()
    )
    if not orm:
        return None
    return Sponsor(
        id=orm.id,
        name=orm.name,
        url=orm.url,
        message=orm.message,
        active_from=orm.active_from,
        active_until=orm.active_until,
        is_active=orm.is_active,
    )


# ── Contact mesajları (roadmap madde 26, 11 Eylül 2026) ─────────────────────────
# /contact formundan gelenler artık DB'ye de yazılıyor (bkz. contact_router) —
# e-posta spam'e düşse/gecikse/başarısız olsa bile mesaj burada görülebilir
# kalıyor. Sponsor listesiyle aynı seviyede: görüntüleme require_moderator
# (router geneli) yeterli, yazma (okundu işaretleme) için ekstra require_admin
# istenmiyor — hassas bir mutasyon değil, moderatör de işaretleyebilir.

def _contact_message_to_dict(orm: ContactMessageORM) -> dict:
    return {
        "id": orm.id,
        "name": orm.name,
        "email": orm.email,
        "category": orm.category,
        "message": orm.message,
        "language": orm.language,
        "is_read": orm.is_read,
        "created_at": orm.created_at,
    }


@router.get("/contact-messages")
def list_contact_messages(db: Session = Depends(get_db)):
    rows = db.query(ContactMessageORM).order_by(text("created_at DESC")).all()
    return [_contact_message_to_dict(r) for r in rows]


@router.patch("/contact-messages/{message_id}/read")
def mark_contact_message_read(message_id: int, db: Session = Depends(get_db)):
    orm = db.get(ContactMessageORM, message_id)
    if not orm:
        raise HTTPException(status_code=404, detail="Contact message not found")
    orm.is_read = True
    db.commit()
    return _contact_message_to_dict(orm)


# ── Güvenlik günlüğü (13 Eylül 2026) ─────────────────────────────────────────
# "Bu IP hangi hesapları açtı? Bu hesap hangi IP'lerden girdi? Kim brute force
# yedi?" — 12 Eylül olayında nginx logu + DB zaman damgası eşleştirerek
# cevaplanan sorular artık tek sorgu. Görüntüleme require_moderator (router
# geneli) yeterli; yazma ucu YOK (olaylar sadece uygulama tarafından üretilir).

def _security_event_to_dict(e) -> dict:
    return {
        "id": e.id, "category": e.category, "event_type": e.event_type,
        "email": e.email, "user_id": e.user_id, "ip": e.ip, "user_agent": e.user_agent,
        "request_id": e.request_id, "path": e.path, "detail": e.detail, "created_at": e.created_at,
    }


@router.get("/security-events")
def list_security_events(
    email: Optional[str] = Query(None, max_length=255),
    ip: Optional[str] = Query(None, max_length=64),
    event_type: Optional[str] = Query(None, max_length=40),
    hours: int = Query(24, ge=1, le=24 * 90),
    limit: int = Query(200, ge=1, le=1000),
    db: Session = Depends(get_db),
):
    since = datetime.now(timezone.utc) - timedelta(hours=hours)
    rows = SecurityEventRepository(db).query(email=email, ip=ip, event_type=event_type, since=since, limit=limit)
    return [_security_event_to_dict(r) for r in rows]
