"""Модульні тести шифрування нотаток (NFR-06), хешування паролів (NFR-07) і JWT."""
import time
import uuid

import jwt
import pytest

from app.core.config import settings
from app.core.crypto import DecryptionError, decrypt, encrypt
from app.core.security import create_access_token, hash_password, verify_password


@pytest.mark.case("S-CH-12")
def test_encrypt_decrypt_roundtrip_and_format():
    aad = uuid.uuid4().bytes
    text = "Привіт 😊 секрет"
    blob = encrypt(text, aad)
    assert decrypt(blob, aad) == text
    assert len(blob) == 12 + len(text.encode()) + 16
    assert text.encode() not in blob


@pytest.mark.case("S-CH-12")
def test_same_text_gives_different_ciphertext():
    aad = uuid.uuid4().bytes
    assert encrypt("однаково", aad) != encrypt("однаково", aad)


@pytest.mark.case("S-CH-12", "S-CH-8")
def test_ciphertext_is_bound_to_its_owner():
    blob = encrypt("чужий секрет", uuid.uuid4().bytes)
    with pytest.raises(DecryptionError):
        decrypt(blob, uuid.uuid4().bytes)


@pytest.mark.case("S-CH-12")
def test_tampered_or_short_ciphertext_is_rejected():
    aad = uuid.uuid4().bytes
    blob = bytearray(encrypt("текст", aad))
    blob[-1] ^= 1
    with pytest.raises(DecryptionError):
        decrypt(bytes(blob), aad)
    with pytest.raises(DecryptionError):
        decrypt(b"short", aad)


@pytest.mark.case("S-CH-13")
def test_passwords_are_hashed_with_argon2id_and_salted():
    h1, h2 = hash_password("Mood2026"), hash_password("Mood2026")
    assert h1.startswith("$argon2id$") and h1 != h2
    assert verify_password("Mood2026", h1) is True
    assert verify_password("Mood2027", h1) is False


@pytest.mark.case("S-CH-6")
def test_access_token_default_lifetime_is_60_minutes():
    token = create_access_token({"sub": "x"})
    payload = jwt.decode(token, settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
    assert 59 * 60 <= payload["exp"] - time.time() <= 60 * 60 + 5
