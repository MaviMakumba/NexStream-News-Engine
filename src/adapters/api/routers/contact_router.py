"""İletişim / telif itirazı formu (/contact) — public, kimlik doğrulama gerektirmez.

Roadmap madde 9 (CLAUDE.md): "/privacy"+"/terms"te "bizimle iletişime geçin"
deniyordu ama gerçek bir kanal yoktu. Buradaki tasarım bilinçli olarak
kişisel e-postayı public'e sergilemiyor — mesaj Resend/SMTP üzerinden
`CONTACT_RECIPIENT_EMAIL`'e iletiliyor, gönderenin adresi Reply-To header'ı
olarak taşınıyor (sahibi doğrudan "yanıtla"ya basabilir).
"""

import logging
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.orm import Session
from typing import Literal, Optional
from src.adapters.notifications.email_adapter import get_email_adapter
from src.adapters.api.limiter import limiter
from src.adapters.repositories.orm_models import ContactMessageORM
from src.infrastructure.config.database import get_db
from src.infrastructure.config.settings import settings

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/contact", tags=["Contact"])


class ContactRequest(BaseModel):
    name: Optional[str] = Field(None, max_length=255)
    email: EmailStr
    category: Literal["general", "takedown"] = "general"
    message: str = Field(..., min_length=1, max_length=5000)
    language: str = Field("TR", max_length=8)


@router.post("/")
@limiter.limit("5/minute")
def submit_contact(request: Request, req: ContactRequest, db: Session = Depends(get_db)):
    """Mesajı hem DB'ye yazar hem `CONTACT_RECIPIENT_EMAIL`'e iletir.

    DB yazma (roadmap madde 26, CLAUDE.md) e-posta denemesinden ÖNCE ve
    KOŞULSUZ yapılır — kanal yapılandırılmamış olsa (503) ya da sağlayıcı
    gönderimi başarısız olsa (502) bile mesaj `/admin/contact-messages`'tan
    görülebilir kalır; e-posta spam'e düşse/gecikse bile kaybolmaz.

    Yapılandırılmamışsa 503 (billing_router'ın "yapılandırılmazsa 503"
    deseniyle aynı) — sessizce console'a düşüp mesajın kaybolması yerine.
    Sağlayıcı gönderimi başarısız olursa 502 (billing_router'daki "Payment
    provider error" ile aynı desen) — forgot-password'ün aksine burada bir
    user-enumeration riski yok, göndereni sessizce oyalamanın faydası yok.
    """
    db.add(ContactMessageORM(
        name=req.name,
        email=req.email,
        category=req.category,
        message=req.message,
        language=req.language,
    ))
    db.commit()

    if not settings.contact_recipient_email:
        raise HTTPException(status_code=503, detail="Contact channel not configured")

    ok = get_email_adapter().send_contact_message(
        to=settings.contact_recipient_email,
        name=req.name or "",
        from_email=req.email,
        category=req.category,
        message=req.message,
        language=req.language,
    )
    if not ok:
        logger.error("İletişim mesajı gönderilemedi: from=%s category=%s", req.email, req.category)
        raise HTTPException(status_code=502, detail="Message could not be delivered")

    logger.info("İletişim mesajı gönderildi: from=%s category=%s", req.email, req.category)
    return {"success": True}
