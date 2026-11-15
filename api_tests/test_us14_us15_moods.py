"""US-14 Запис настрою, US-15 список записів, S-CH-8, S-CH-10, S-CH-11."""
import time
from datetime import datetime, timedelta

import pytest


def _mood(user, **body):
    return user.post("/moods", json=body)


@pytest.mark.case("TC-14-1")
def test_entry_with_mood_and_note_is_saved_and_first_in_list(user):
    r = _mood(user, score=4, note="Гарний день, гуляла в парку")
    assert r.status_code == 201, r.text
    e = r.json()
    assert e["score"] == 4 and e["note"] == "Гарний день, гуляла в парку"
    assert e["status"] == "confirmed" and e["source"] == "manual" and e["is_crisis_detected"] is False
    logged = datetime.fromisoformat(e["logged_at"].replace("Z", "+00:00"))
    assert abs((datetime.now(logged.tzinfo) - logged).total_seconds()) < 120  # поточна дата і час
    items = user.get("/moods").json()["items"]
    assert items[0]["id"] == e["id"]


@pytest.mark.case("TC-14-2")
def test_entry_without_note_is_saved(user):
    r = _mood(user, score=3)
    assert r.status_code == 201 and r.json()["note"] is None
    r2 = _mood(user, score=3, note="   ")
    assert r2.status_code == 201 and r2.json()["note"] is None
    assert user.get("/moods").json()["total"] == 2


@pytest.mark.case("TC-14-3")
@pytest.mark.parametrize("body", [{"note": "Тест"}, {"score": None, "note": "Тест"}, {"score": 0}, {"score": 6}, {"score": "abc"}, {"score": 3.5}])
def test_entry_without_valid_mood_is_rejected(user, body):
    r = _mood(user, **body)
    assert r.status_code == 422, r.text
    assert user.get("/moods").json()["total"] == 0


@pytest.mark.case("TC-14-1")
def test_note_length_boundary_2000(user):
    assert _mood(user, score=3, note="а" * 2000).status_code == 201
    assert _mood(user, score=3, note="а" * 2001).status_code == 422


@pytest.mark.case("TC-14-1")
def test_entry_can_be_edited_within_24_hours_and_deadline_is_reported(user):
    e = _mood(user, score=2, note="було важко").json()
    created = datetime.fromisoformat(e["created_at"].replace("Z", "+00:00"))
    until = datetime.fromisoformat(e["editable_until"].replace("Z", "+00:00"))
    assert until - created == timedelta(hours=24)
    r = user.patch(f"/moods/{e['id']}", json={"score": 4, "note": "стало краще"})
    assert r.status_code == 200 and r.json()["score"] == 4 and r.json()["note"] == "стало краще"


@pytest.mark.case("TC-15-1")
def test_list_is_newest_first_and_has_date_mood_note(user):
    ids = []
    for score, note in [(1, "перший"), (3, "другий"), (5, "третій")]:
        ids.append(_mood(user, score=score, note=note).json()["id"])
        time.sleep(0.05)
    data = user.get("/moods").json()
    assert [i["id"] for i in data["items"]] == list(reversed(ids))
    first = data["items"][0]
    assert {"logged_at", "score", "note"} <= first.keys() and first["note"] == "третій"
    assert data["total"] == 3 and data["limit"] == 20 and data["offset"] == 0


@pytest.mark.case("TC-15-1")
def test_list_pagination_and_bounds(user):
    for i in range(5):
        _mood(user, score=3, note=f"n{i}")
    page = user.get("/moods", params={"limit": 2, "offset": 2}).json()
    assert len(page["items"]) == 2 and page["total"] == 5
    for bad in ({"limit": 0}, {"limit": 101}, {"limit": -1}, {"offset": -1}):
        assert user.get("/moods", params=bad).status_code == 422


@pytest.mark.case("TC-15-2")
def test_new_user_has_empty_list(user):
    data = user.get("/moods").json()
    assert data["items"] == [] and data["total"] == 0


@pytest.mark.case("TC-15-1")
def test_delete_entry_removes_it_from_list(user):
    e = _mood(user, score=3, note="x").json()
    assert user.delete(f"/moods/{e['id']}").status_code == 204
    assert user.get(f"/moods/{e['id']}").status_code == 404
    assert user.get("/moods").json()["total"] == 0


@pytest.mark.case("S-CH-8")
def test_other_users_entry_is_not_accessible(user, other_user):
    e = _mood(user, score=4, note="секрет").json()
    path = f"/moods/{e['id']}"
    for resp in (other_user.get(path), other_user.patch(path, json={"score": 1}), other_user.delete(path),
                 other_user.post(path + "/comments", json={"text": "hi"}), other_user.get(path + "/comments")):
        assert resp.status_code in (403, 404), resp.text
        assert "секрет" not in resp.text
    assert other_user.get("/moods").json()["total"] == 0
    assert user.get(path).json()["note"] == "секрет"


@pytest.mark.case("S-CH-8")
def test_other_users_tag_cannot_be_used_or_deleted(user, other_user):
    tag = user.post("/tags", json={"name": "Мій тег"}).json()
    assert _mood(other_user, score=3, tag_ids=[tag["id"]]).status_code in (403, 404)
    assert other_user.delete(f"/tags/{tag['id']}").status_code in (403, 404)


@pytest.mark.case("S-CH-10")
@pytest.mark.parametrize("note", ["' OR 1=1 --", "'; DROP TABLE mood_entries; --", "\" OR \"\"=\""])
def test_sql_injection_in_note_is_stored_as_plain_text(user, note):
    r = _mood(user, score=3, note=note)
    assert r.status_code == 201 and r.json()["note"] == note
    assert user.get("/moods").status_code == 200


@pytest.mark.case("S-CH-11")
@pytest.mark.parametrize("note", ["<script>alert(1)</script>", "<img src=x onerror=alert(1)>", "Привіт 😊 \"quotes\" & 'single' \\ %s {{7*7}}", "рядок1\nрядок2\t\u202eRTL"])
def test_html_and_special_characters_roundtrip_unchanged(user, note):
    created = _mood(user, score=3, note=note).json()
    assert created["note"] == note.strip()
    assert user.get(f"/moods/{created['id']}").json()["note"] == note.strip()
    assert user.get("/moods").headers["content-type"].startswith("application/json")


@pytest.mark.case("S-CH-10")
def test_invalid_uuid_and_naive_dates_give_validation_errors_not_500(user):
    assert user.get("/moods/not-a-uuid").status_code == 422
    assert user.get("/moods", params={"logged_from": "2026-01-01T00:00:00"}).status_code == 422
