"""İletişim / telif itirazı formu (/contact) — public, kimlik doğrulama gerektirmez.

Sahibinin kişisel adresi hiçbir yerde gösterilmez: mesaj `CONTACT_RECIPIENT_EMAIL`'e
iletilir, gönderenin adresi Reply-To olarak taşınır.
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

    DB yazma e-posta denemesinden ÖNCE ve KOŞULSUZ yapılır: kanal yapılandırılmamış
    (503) ya da gönderim başarısız (502) olsa bile mesaj `/admin/contact-messages`'ta
    görünür. forgot-password'ün aksine burada hatayı göstermenin user-enumeration
    riski yok.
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
