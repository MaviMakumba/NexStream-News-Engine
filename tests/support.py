"""Birden fazla test dosyasının paylaştığı kurulum yardımcıları."""

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import src.adapters.repositories.orm_models  # noqa: F401 — tabloları Base'e kaydeder
from src.infrastructure.config.database import Base


def make_session():
    """Boş, bellek içi veritabanına bağlı oturum."""
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)()


def override_news_service(app_client, service):
    """NewsService yerine sahtesini koyar. Geri almak gerekmez: `app_client` her testte
    uygulamayı baştan kurar."""
    from src.dependencies import get_news_service
    app_client.app.dependency_overrides[get_news_service] = lambda: service
