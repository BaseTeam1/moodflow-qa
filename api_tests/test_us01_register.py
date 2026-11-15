"""US-01 Реєстрація (Email + пароль). TC-1-1 … TC-1-6, S-CH-1."""
import pytest

from api_tests.helpers import PASSWORD, login, register_payload, years_ago


@pytest.mark.case("TC-1-1")
def test_register_with_valid_data_creates_account(client):
    """TC-1-1: пароль рівно з 8 символів (межа допустимого) приймається, пароль у відповіді відсутній."""
    payload = register_payload(password="Mood2026")  # 8 символів
    r = client.post("/auth/register", json=payload)
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["email"] == payload["email"]
    assert body["is_active"] is True
    assert "password" not in body and "hashed_password" not in body
    assert login(client, payload["email"], payload["password"]).status_code == 200


@pytest.mark.case("TC-1-2")
def test_register_duplicate_email_is_rejected(client):
    payload = register_payload()
    assert client.post("/auth/register", json=payload).status_code == 201
    r = client.post("/auth/register", json=payload)
    assert r.status_code == 400
    assert r.json()["error"]["code"] == "email_already_registered"


@pytest.mark.case("TC-1-2")
def test_register_duplicate_email_ignores_letter_case(client):
    payload = register_payload()
    assert client.post("/auth/register", json=payload).status_code == 201
    r = client.post("/auth/register", json={**payload, "email": payload["email"].upper()})
    assert r.status_code == 400
    assert r.json()["error"]["code"] == "email_already_registered"


@pytest.mark.case("TC-1-3", "S-CH-1")
@pytest.mark.parametrize(
    "password",
    [
        "Mood202",        # 7 символів: межа недопустимого
        "MoodFlowApp",    # лише літери
        "12345678",       # лише цифри
        "a" * 129 + "1",  # довше 128
    ],
)
def test_register_rejects_password_not_meeting_rules(client, password):
    r = client.post("/auth/register", json=register_payload(password=password))
    assert r.status_code == 422, f"пароль {password[:12]!r} не мав бути прийнятий: {r.text}"
    assert r.json()["error"]["code"] == "validation_error"
    assert any("password" in d["loc"] for d in r.json()["error"]["details"])


@pytest.mark.case("TC-1-3", "S-CH-1")
@pytest.mark.parametrize("password", ["Mood2026", "Пароль2026", "a" * 127 + "1"])
def test_register_accepts_boundary_valid_passwords(client, password):
    """8 символів, кирилиця й 128 символів — допустимі."""
    r = client.post("/auth/register", json=register_payload(password=password))
    assert r.status_code == 201, r.text


@pytest.mark.case("TC-1-4")
@pytest.mark.parametrize("email", ["testgmail.com", "test@", "@gmail.com", "te st@gmail.com", "test@@gmail.com"])
def test_register_rejects_invalid_email_format(client, email):
    r = client.post("/auth/register", json=register_payload(email=email))
    assert r.status_code == 422, r.text
    assert any("email" in d["loc"] for d in r.json()["error"]["details"])


@pytest.mark.case("TC-1-5")
def test_register_under_14_requires_parent_email_and_consent(client):
    """BR8: 13 років — потрібні і email батьків, і підтвердження згоди."""
    dob = years_ago(13).isoformat()
    assert client.post("/auth/register", json=register_payload(birth_date=dob)).status_code == 422
    only_email = register_payload(birth_date=dob, parent_email="parent@example.com")
    assert client.post("/auth/register", json=only_email).status_code == 422
    only_consent = register_payload(birth_date=dob, parent_consent_confirmed=True)
    assert client.post("/auth/register", json=only_consent).status_code == 422
    full = register_payload(birth_date=dob, parent_email="parent@example.com", parent_consent_confirmed=True)
    r = client.post("/auth/register", json=full)
    assert r.status_code == 201, r.text
    assert r.json()["parent_consent_confirmed"] is True


@pytest.mark.case("TC-1-5")
def test_register_exactly_14_needs_no_parent_consent(client):
    """Межа: сьогодні виповнилося 14 — дозволено без згоди; завтра виповниться 14 — ще потрібна згода."""
    ok = client.post("/auth/register", json=register_payload(birth_date=years_ago(14).isoformat()))
    assert ok.status_code == 201, ok.text
    still_13 = client.post("/auth/register", json=register_payload(birth_date=years_ago(14, extra_days=1).isoformat()))
    assert still_13.status_code == 422, still_13.text


@pytest.mark.case("TC-1-6")
def test_register_with_empty_body_marks_every_required_field(client):
    r = client.post("/auth/register", json={})
    assert r.status_code == 422
    missing = {d["loc"][-1] for d in r.json()["error"]["details"]}
    assert {"email", "password", "birth_date"} <= missing


@pytest.mark.case("TC-1-6")
@pytest.mark.parametrize("field", ["email", "password", "birth_date"])
def test_register_requires_each_field(client, field):
    payload = register_payload()
    payload.pop(field)
    r = client.post("/auth/register", json=payload)
    assert r.status_code == 422
    assert any(field in d["loc"] for d in r.json()["error"]["details"])


@pytest.mark.case("TC-1-5")
@pytest.mark.bug("BUG-003")
def test_register_rejects_birth_date_in_the_future(client):
    """BUG-003: мобільний клієнт забороняє майбутню дату, але API її приймає (якщо вказано згоду батьків)."""
    future = years_ago(0, extra_days=30).isoformat()
    payload = register_payload(birth_date=future, parent_email="parent@example.com", parent_consent_confirmed=True)
    r = client.post("/auth/register", json=payload)
    assert r.status_code == 422, f"BUG-003: акаунт створено з датою народження в майбутньому: {r.status_code} {r.text[:150]}"


@pytest.mark.case("TC-1-5")
@pytest.mark.bug("BUG-003")
def test_register_rejects_implausible_birth_date(client):
    """BUG-003: клієнт відхиляє вік понад 120 років (Validators.birthDate), сервер приймає 1800 рік."""
    r = client.post("/auth/register", json=register_payload(birth_date="1800-01-01"))
    assert r.status_code == 422, f"BUG-003: прийнято дату народження 1800-01-01: {r.status_code}"
