from datetime import datetime, timedelta, timezone

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from src.adapters.repositories.user_repository import UserRepository
from src.domain.models.user import PasswordResetToken
from src.infrastructure.config.database import Base


def _repo():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    return UserRepository(sessionmaker(bind=engine)())


def test_revoke_reset_tokens_only_affects_that_user():
    """Şifre değişince eski sıfırlama bağlantısıyla hesaba geri dönülemez."""
    repo = _repo()
    expires = datetime.now(timezone.utc) + timedelta(hours=1)
    for user_id, token in [(1, "a"), (1, "b"), (2, "c")]:
        repo.create_reset_token(PasswordResetToken(user_id=user_id, token=token, expires_at=expires))

    repo.revoke_reset_tokens(1)

    assert [repo.get_reset_token(t).used for t in "abc"] == [True, True, False]
    assert repo.mark_reset_token_used("a") is False
    assert repo.mark_reset_token_used("c") is True
