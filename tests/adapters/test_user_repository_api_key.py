"""Kullanıcı API anahtarı DB'de yalnız SHA-256 hash olarak durur."""

import hashlib

from src.adapters.repositories.user_repository import UserRepository, hash_api_key
from src.adapters.repositories.orm_models import UserORM
from tests.support import make_session


def _user(db):
    row = UserORM(email="k@test.com", password_hash="h")
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def test_hash_api_key_is_sha256_hex():
    assert hash_api_key("nxs_abc") == hashlib.sha256(b"nxs_abc").hexdigest()
    assert len(hash_api_key("nxs_abc")) == 64


def test_set_api_key_stores_hash_not_raw_key():
    db = make_session()
    row = _user(db)
    UserRepository(db).set_api_key(row.id, "nxs_raw-secret")
    db.refresh(row)
    assert row.api_key != "nxs_raw-secret"
    assert row.api_key == hash_api_key("nxs_raw-secret")


def test_get_by_api_key_resolves_raw_key():
    db = make_session()
    row = _user(db)
    repo = UserRepository(db)
    repo.set_api_key(row.id, "nxs_raw-secret")
    found = repo.get_by_api_key("nxs_raw-secret")
    assert found is not None and found.id == row.id


def test_get_by_api_key_rejects_stored_hash_as_credential():
    """DB'den sızan hash'in kendisi anahtar olarak KULLANILAMAMALI."""
    db = make_session()
    row = _user(db)
    repo = UserRepository(db)
    repo.set_api_key(row.id, "nxs_raw-secret")
    assert repo.get_by_api_key(hash_api_key("nxs_raw-secret")) is None


def test_set_api_key_none_revokes():
    db = make_session()
    row = _user(db)
    repo = UserRepository(db)
    repo.set_api_key(row.id, "nxs_raw-secret")
    repo.set_api_key(row.id, None)
    db.refresh(row)
    assert row.api_key is None
    assert repo.get_by_api_key("nxs_raw-secret") is None
