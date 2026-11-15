"""US-03 Відновлення пароля (код з листа), US-04 профіль / зміна email. TC-3-x, F-CH-1…4."""
import time

import pytest

from api_tests.helpers import (
    create_user, db_execute, email_was_logged_for, last_email_code, login, unique_email,
)


def _request_reset(client, email):
    return client.post("/auth/password-reset/request", json={"email": email})


@pytest.mark.case("TC-3-1")
def test_password_reset_full_flow(client, user):
    """Реалізовано кодом з 6 цифр (а не посиланням, як у тексті TC-3-1)."""
    assert _request_reset(client, user.email).status_code == 204
    code = last_email_code(user.email)
    r = client.post("/auth/password-reset/confirm", json={"email": user.email, "code": code, "new_password": "NewMood2026"})
    assert r.status_code == 204, r.text
    assert login(client, user.email, "NewMood2026").status_code == 200
    old = login(client, user.email, user.password)
    assert old.status_code == 401 and old.json()["error"]["code"] == "invalid_credentials"
    assert client.get("/auth/me", headers=user.headers).status_code == 401  # старі сесії скинуто


@pytest.mark.case("TC-3-1")
def test_password_reset_code_is_single_use_and_wrong_code_rejected(client, user):
    _request_reset(client, user.email)
    code = last_email_code(user.email)
    wrong = "000000" if code != "000000" else "111111"
    r = client.post("/auth/password-reset/confirm", json={"email": user.email, "code": wrong, "new_password": "NewMood2026"})
    assert r.status_code == 400 and r.json()["error"]["code"] == "invalid_code"
    ok = client.post("/auth/password-reset/confirm", json={"email": user.email, "code": code, "new_password": "NewMood2026"})
    assert ok.status_code == 204
    again = client.post("/auth/password-reset/confirm", json={"email": user.email, "code": code, "new_password": "Third2026"})
    assert again.status_code == 400


@pytest.mark.case("TC-3-1")
def test_password_reset_rejects_weak_new_password(client, user):
    _request_reset(client, user.email)
    code = last_email_code(user.email)
    for pw in ("short1", "OnlyLettersHere"):
        r = client.post("/auth/password-reset/confirm", json={"email": user.email, "code": code, "new_password": pw})
        assert r.status_code == 422


@pytest.mark.case("TC-3-2")
def test_password_reset_for_unknown_email_is_neutral(client, user):
    ghost = unique_email("nobody")
    known = _request_reset(client, user.email)
    unknown = _request_reset(client, ghost)
    assert unknown.status_code == known.status_code == 204
    assert unknown.content == known.content
    logged = email_was_logged_for(ghost)
    if logged is not None:
        assert logged is False, "лист надіслано на неіснуючу адресу"


@pytest.mark.case("TC-3-3")
@pytest.mark.db
def test_expired_reset_code_is_rejected_and_password_unchanged(client, user):
    _request_reset(client, user.email)
    code = last_email_code(user.email)
    db_execute(
        "UPDATE verification_codes SET expires_at = now() - interval '1 minute' "
        "WHERE user_id = %s::uuid AND used_at IS NULL", (user.id,),
    )
    r = client.post("/auth/password-reset/confirm", json={"email": user.email, "code": code, "new_password": "NewMood2026"})
    assert r.status_code == 400 and r.json()["error"]["code"] == "invalid_code"
    assert login(client, user.email, user.password).status_code == 200


@pytest.mark.case("TC-3-3")
def test_reset_code_is_locked_after_5_wrong_attempts(client, user):
    _request_reset(client, user.email)
    code = last_email_code(user.email)
    wrong = "000000" if code != "000000" else "111111"
    for _ in range(5):
        client.post("/auth/password-reset/confirm", json={"email": user.email, "code": wrong, "new_password": "NewMood2026"})
    r = client.post("/auth/password-reset/confirm", json={"email": user.email, "code": code, "new_password": "NewMood2026"})
    assert r.status_code == 400, "правильний код після 5 помилок мав бути заблокований"


# ---------------- US-04 ----------------

@pytest.mark.case("F-CH-1")
def test_name_can_be_changed(client, user):
    r = user.patch("/auth/me", json={"first_name": "Оксана"})
    assert r.status_code == 200 and r.json()["first_name"] == "Оксана"
    assert user.get("/auth/me").json()["first_name"] == "Оксана"


@pytest.mark.case("F-CH-2")
def test_email_change_with_code_from_new_address(client, user):
    new = unique_email("new")
    assert user.post("/auth/me/email-change", json={"new_email": new, "password": user.password}).status_code == 204
    code = last_email_code(new)
    r = user.post("/auth/me/email-change/confirm", json={"code": code})
    assert r.status_code == 200 and r.json()["email"] == new
    assert login(client, new, user.password).status_code == 200
    assert login(client, user.email, user.password).status_code == 401


@pytest.mark.case("F-CH-3")
def test_email_change_rejects_invalid_format(client, user):
    r = user.post("/auth/me/email-change", json={"new_email": "not-an-email", "password": user.password})
    assert r.status_code == 422


@pytest.mark.case("F-CH-4")
def test_email_change_to_email_of_another_account_is_rejected(client, user, other_user):
    r = user.post("/auth/me/email-change", json={"new_email": other_user.email, "password": user.password})
    assert r.status_code == 400 and r.json()["error"]["code"] == "email_already_registered"


@pytest.mark.case("F-CH-2")
def test_email_change_requires_current_password_and_is_not_401(client, user):
    r = user.post("/auth/me/email-change", json={"new_email": unique_email(), "password": "Wrong2026"})
    assert r.status_code == 400 and r.json()["error"]["code"] == "invalid_password"


@pytest.mark.case("F-CH-1")
def test_birth_date_cannot_be_changed(client, user):
    r = user.patch("/auth/me", json={"birth_date": "1990-01-01"})
    assert r.status_code == 422 and r.json()["error"]["code"] == "birth_date_readonly"
