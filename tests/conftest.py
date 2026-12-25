import asyncio
import pytest
from unittest.mock import patch, MagicMock, AsyncMock


@pytest.fixture(autouse=True)
def _no_real_sentry_calls():
    """Hiçbir test gerçek Sentry'ye olay göndermesin: `app_client` `src.main`'i yeniden
    yükler, o da `init_sentry` çağırır; yerel .env'de gerçek bir DSN durabilir."""
    with patch("sentry_sdk.init"):
        yield


@pytest.fixture(autouse=True)
def _no_real_email_calls():
    """Hiçbir test gerçek mail göndermesin (.env'de gerçek SMTP/Resend bilgisi durabilir).

    Tek tek adapter'lar yerine ağ SINIRI kapatılır, yeni bir uç mock'u unutsa da sızmaz.
    Testlerin kendi patch'leri bunun üstüne güvenle katmanlanır."""
    with patch("smtplib.SMTP"), patch("requests.post"):
        yield


@pytest.fixture(autouse=True)
def _reset_rate_limiter():
    """Limiter tek bir singleton, sayaçları testler arasında birikir; her testten önce
    sıfırlanır ki sonraki testler 429 almasın."""
    from src.adapters.api.limiter import limiter
    limiter.reset()
    yield


@pytest.fixture
def app_client():
    """DB ve Kafka bağlantısı olmadan FastAPI TestClient döner.

    Uygulama her testte baştan kurulur, bu yüzden `dependency_overrides`'ı geri almak
    gerekmez. `SessionLocal` de patch'lenir: kullanım kaydı görevi yoksa gerçek
    veritabanına bağlanmayı deneyip her testi ~2 sn yavaşlatır.
    """
    async def _noop_broadcast(*args, **kwargs):
        """Test sırasında DB polling task'ını bastır."""
        await asyncio.sleep(9999)

    with patch("src.infrastructure.config.database.engine") as mock_engine, \
         patch("src.infrastructure.config.database.Base") as mock_base, \
         patch("src.infrastructure.config.database.SessionLocal"), \
         patch("src.adapters.messaging.kafka_publisher.KafkaPublisherAdapter") as mock_kafka, \
         patch("src.dependencies.get_search_repository"), \
         patch("src.main._broadcast_new_articles", side_effect=_noop_broadcast), \
         patch("src.main.run_newsletter_job", side_effect=_noop_broadcast), \
         patch("src.main.run_retention_job", side_effect=_noop_broadcast), \
         patch("src.main.run_tls_expiry_job", side_effect=_noop_broadcast):
        mock_base.metadata.create_all = MagicMock()

        mock_kafka_instance = AsyncMock()
        mock_kafka_instance.start = AsyncMock(return_value=None)
        mock_kafka_instance.stop = AsyncMock(return_value=None)
        mock_kafka.return_value = mock_kafka_instance

        import importlib
        import src.main
        importlib.reload(src.main)
        from src.main import app
        from fastapi.testclient import TestClient
        with TestClient(app) as client:
            yield client
