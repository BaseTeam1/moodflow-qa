"""Безпека на рівні БД і логів: S-CH-12, S-CH-13, S-CH-16, S-CH-19. Потрібні QA_DATABASE_URL / QA_BACKEND_LOG_CMD."""
import re
import uuid

import pytest

from api_tests.helpers import backend_log, create_user, db_fetch, login, unique_email


@pytest.mark.case("S-CH-12", "S-CH-16")
@pytest.mark.db
def test_notes_and_chat_messages_are_encrypted_in_database(client, user):
    secret = f"СекретнийТекст{uuid.uuid4().hex[:8]}"
    user.post("/moods", json={"score": 3, "note": secret})
    user.post("/moods", json={"score": 3, "note": secret})
    user.put("/ai/consent")
    cid = user.post("/ai/conversations").json()["id"]
    user.post(f"/ai/conversations/{cid}/messages", json={"content": secret})

    notes = [bytes(r[0]) for r in db_fetch("SELECT encrypted_note FROM mood_entries WHERE user_id=%s::uuid", (user.id,))]
    chats = [bytes(r[0]) for r in db_fetch("SELECT encrypted_content FROM ai_messages WHERE user_id=%s::uuid", (user.id,))]
    assert len(notes) == 2 and len(chats) == 2
    for blob in notes + chats:
        assert secret.encode() not in blob, "відкритий текст у БД"
    assert len(notes[0]) == 12 + len(secret.encode()) + 16  # nonce + текст + тег GCM
    assert notes[0] != notes[1], "однакові нотатки дали однаковий шифртекст (nonce не змінюється)"
    # адміністратор БД бачить акаунт, але не бачить тексту жодної колонки
    row = db_fetch("SELECT * FROM users WHERE id=%s::uuid", (user.id,))[0]
    assert secret not in str(row)


@pytest.mark.case("S-CH-13")
@pytest.mark.db
def test_passwords_are_stored_as_argon2id_hashes(client, user):
    (hashed,) = db_fetch("SELECT hashed_password FROM users WHERE id=%s::uuid", (user.id,))[0]
    assert hashed.startswith("$argon2id$"), hashed[:20]
    assert user.password not in hashed


@pytest.mark.case("S-CH-19")
def test_server_logs_do_not_contain_passwords_tokens_or_notes(client):
    pw = "Qa" + uuid.uuid4().hex[:12]
    note = "ПриватнаНотатка" + uuid.uuid4().hex[:8]
    email = unique_email("logs")
    client.post("/auth/register", json={"email": email, "password": pw, "birth_date": "2000-01-01"})
    token = login(client, email, pw).json()["access_token"]
    h = {"Authorization": f"Bearer {token}"}
    client.post("/moods", json={"score": 1, "note": note + " хочу померти"})  # викликає запис у лог про кризу
    client.post("/auth/login", data={"username": email, "password": pw + "x"})
    log = backend_log()
    if log is None:
        pytest.skip("QA_BACKEND_LOG_CMD не задано")
    for label, secret in (("пароль", pw), ("токен", token), ("нотатка", note)):
        assert secret not in log, f"у логах сервера знайдено {label}"
    assert not re.search(r"eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.", log), "у логах є JWT"
