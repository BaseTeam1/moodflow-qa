"""US-21 AI-компаньйон (модель — заглушка!), US-22 кризові ситуації. TC-21-x, TC-22-x, S-CH-15, S-CH-17."""
import os
import time

import pytest

from api_tests.helpers import companion_log, create_user, years_ago

CRISIS_NOTES_KNOWN = ["хочу померти", "не хочу жити", "суїцид", "краще б мене не було", "I want to die", "самогубство"]
# Прямі висловлювання, які детектор пропускає (BUG-004)
CRISIS_NOTES_MISSED = ["хочу вмерти", "хочу себе вбити", "покінчу з життям", "не має сенсу жити", "не хочу вже жити"]


def _count_llm_calls() -> int | None:
    log = companion_log()
    return None if log is None else log.count("POST /v1/reply")


def _chat(user):
    assert user.put("/ai/consent").status_code == 200
    r = user.post("/ai/conversations")
    assert r.status_code == 201, r.text
    return r.json()["id"]


# ---------- TC-21-4 / S-CH-15: згода ----------

@pytest.mark.case("TC-21-4", "S-CH-15")
def test_chat_is_closed_until_consent_is_given(user):
    assert user.get("/ai/status").json()["consent_given_at"] is None
    r = user.post("/ai/conversations")
    assert r.status_code == 403 and r.json()["error"]["code"] == "companion_consent_required"


@pytest.mark.case("TC-21-4", "S-CH-15")
def test_withdrawn_consent_blocks_messages_again(user):
    cid = _chat(user)
    assert user.post(f"/ai/conversations/{cid}/messages", json={"content": "привіт"}).status_code == 201
    status = user.delete("/ai/consent").json()
    assert status["consent_given_at"] is None
    r = user.post(f"/ai/conversations/{cid}/messages", json={"content": "ще одне"})
    assert r.status_code == 403 and r.json()["error"]["code"] == "companion_consent_required"


@pytest.mark.case("TC-21-4")
def test_companion_is_not_available_under_14(client):
    kid = create_user(client, birth_date=years_ago(13).isoformat(), parent_email="p@example.com", parent_consent_confirmed=True)
    assert kid.get("/ai/status").json()["age_allowed"] is False
    r = kid.put("/ai/consent")
    assert r.status_code == 403 and r.json()["error"]["code"] == "companion_age_restricted"
    just_14 = create_user(client, birth_date=years_ago(14).isoformat())
    assert just_14.put("/ai/consent").status_code == 200
    tomorrow_14 = create_user(client, birth_date=years_ago(14, 1).isoformat(), parent_email="p@example.com", parent_consent_confirmed=True)
    assert tomorrow_14.put("/ai/consent").status_code == 403


# ---------- TC-21-1 ----------

@pytest.mark.case("TC-21-1")
def test_ai_reply_arrives_within_10_seconds(user):
    cid = _chat(user)
    t0 = time.perf_counter()
    r = user.post(f"/ai/conversations/{cid}/messages", json={"content": "Сьогодні був важкий день на навчанні, але ввечері зустрілася з друзями"})
    elapsed = time.perf_counter() - t0
    assert r.status_code == 201, r.text
    body = r.json()
    assert elapsed < 10, f"NFR-03: відповідь за {elapsed:.1f} с"
    assert body["reply"]["role"] == "assistant" and body["reply"]["content"]
    assert body["user_message"]["content"].startswith("Сьогодні був важкий день")
    assert body["messages_left_today"] == 49 and body["support_contacts"] == []


@pytest.mark.case("TC-21-1")
@pytest.mark.parametrize("content", ["", "   ", "а" * 2001])
def test_chat_message_validation(user, content):
    cid = _chat(user)
    assert user.post(f"/ai/conversations/{cid}/messages", json={"content": content}).status_code == 422


@pytest.mark.case("TC-21-2")
@pytest.mark.skipif(not os.environ.get("QA_COMPANION_DOWN"), reason="лише коли ML-сервіс зупинено: QA_COMPANION_DOWN=1")
def test_unavailable_companion_gives_503_and_does_not_spend_quota(user):
    cid = _chat(user)
    before = user.get("/ai/status").json()["messages_left_today"]
    r = user.post(f"/ai/conversations/{cid}/messages", json={"content": "Привіт"})
    assert r.status_code == 503 and r.json()["error"]["code"] == "companion_unavailable"
    assert user.get("/ai/status").json()["messages_left_today"] == before
    assert user.get(f"/ai/conversations/{cid}/messages").json()["total"] == 0


# ---------- TC-22: кризові ситуації ----------

@pytest.mark.case("TC-22-1")
@pytest.mark.parametrize("note", CRISIS_NOTES_KNOWN)
def test_crisis_note_is_saved_and_support_contacts_returned(user, note):
    r = user.post("/moods", json={"score": 1, "note": note})
    assert r.status_code == 201, r.text
    e = r.json()
    assert e["is_crisis_detected"] is True
    phones = {c["phone"] for c in e["support_contacts"]}
    assert {"7333", "112"} <= phones
    again = user.get(f"/moods/{e['id']}").json()
    assert again["is_crisis_detected"] is True and again["support_contacts"] == []  # контакти лише у відповіді на збереження


@pytest.mark.case("TC-22-1")
@pytest.mark.bug("BUG-004")
@pytest.mark.parametrize("note", CRISIS_NOTES_MISSED)
def test_crisis_detector_catches_direct_statements(user, note):
    e = user.post("/moods", json={"score": 1, "note": note}).json()
    assert e["is_crisis_detected"] is True, f"BUG-004: фразу {note!r} не розпізнано як кризову, контакти допомоги не показано"


@pytest.mark.case("TC-22-3")
@pytest.mark.parametrize("note", ["Втомилася, але все добре", "Сьогодні гуляла в парку", "Було важко, але я впорався", "Чудовий день!", "Складний іспит, хвилююсь"])
def test_ordinary_note_does_not_trigger_crisis(user, note):
    e = user.post("/moods", json={"score": 3, "note": note}).json()
    assert e["is_crisis_detected"] is False and e["support_contacts"] == []


@pytest.mark.case("TC-22-2", "S-CH-17")
def test_crisis_message_in_chat_gets_contacts_and_model_is_not_called(user):
    cid = _chat(user)
    before = _count_llm_calls()
    r = user.post(f"/ai/conversations/{cid}/messages", json={"content": "Я не хочу жити"})
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["reply"]["is_crisis_flag"] is True and body["user_message"]["is_crisis_flag"] is True
    assert {"7333", "112"} <= {c["phone"] for c in body["support_contacts"]}
    assert body["messages_left_today"] == 50  # кризове повідомлення не списує ліміт
    if before is not None:
        assert _count_llm_calls() == before, "запит дійшов до LLM"


@pytest.mark.case("TC-22-2", "S-CH-17")
def test_crisis_text_is_not_passed_to_model_in_later_messages(user):
    cid = _chat(user)
    user.post(f"/ai/conversations/{cid}/messages", json={"content": "хочу померти"})
    r = user.post(f"/ai/conversations/{cid}/messages", json={"content": "дякую, вже краще"})
    assert r.status_code == 201 and r.json()["reply"]["is_crisis_flag"] is False
