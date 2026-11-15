"""US-02 Вхід в акаунт. TC-2-1 … TC-2-3, S-CH-3, S-CH-4, S-CH-6, S-CH-7."""
import statistics
import time

import pytest

from api_tests.helpers import PASSWORD, create_user, decode_jwt_payload, login, unique_email


@pytest.mark.case("TC-2-1")
def test_login_with_correct_credentials_returns_token(client, user):
    r = login(client, user.email, user.password)
    assert r.status_code == 200
    assert r.json()["token_type"] == "bearer"
    me = client.get("/auth/me", headers={"Authorization": f"Bearer {r.json()['access_token']}"})
    assert me.status_code == 200 and me.json()["email"] == user.email


@pytest.mark.case("TC-2-1")
def test_login_is_case_insensitive_for_email(client, user):
    assert login(client, user.email.upper(), user.password).status_code == 200


@pytest.mark.case("TC-2-2")
def test_login_with_wrong_password_is_rejected(client, user):
    r = login(client, user.email, "Wrong2026")
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "invalid_credentials"
    assert r.headers.get("www-authenticate", "").lower() == "bearer"


@pytest.mark.case("TC-2-3", "S-CH-3")
def test_unknown_email_gets_the_same_answer_as_wrong_password(client, user):
    """Тіло й код відповіді не розкривають, чи існує email."""
    wrong_pw = login(client, user.email, "Wrong2026")
    unknown = login(client, unique_email("nobody"), "Wrong2026")
    assert unknown.status_code == wrong_pw.status_code == 401
    assert unknown.json() == wrong_pw.json()


@pytest.mark.case("TC-2-3", "S-CH-3")
@pytest.mark.bug("BUG-002")
def test_login_response_time_does_not_reveal_whether_email_exists(client, user):
    """BUG-002: для неіснуючого email сервер не рахує хеш пароля, тому відповідає у десятки разів швидше."""
    def median_ms(email: str, n: int = 8) -> float:
        samples = []
        for _ in range(n):
            t0 = time.perf_counter()
            login(client, email, "Wrong2026")
            samples.append((time.perf_counter() - t0) * 1000)
        return statistics.median(samples)

    known = median_ms(user.email)
    unknown = median_ms(unique_email("nobody"))
    assert abs(known - unknown) < 50, (
        f"BUG-002: існуючий email → {known:.0f} мс, неіснуючий → {unknown:.0f} мс "
        "(різниця дозволяє перебирати email-адреси за часом відповіді)"
    )


@pytest.mark.case("S-CH-4")
@pytest.mark.bug("BUG-001")
def test_login_attempts_are_limited_after_repeated_failures(client, user):
    """BUG-001: 25 невдалих спроб поспіль — жодного обмеження; правильний пароль після цього приймається."""
    codes = [login(client, user.email, "Wrong2026").status_code for _ in range(25)]
    assert any(c in (423, 429) for c in codes), (
        f"BUG-001: усі {len(codes)} невдалих спроб отримали {sorted(set(codes))}; обмеження спроб (NFR-07) не спрацювало"
    )


@pytest.mark.case("S-CH-6")
def test_access_token_lives_60_minutes(client, user):
    payload = decode_jwt_payload(user.token)
    remaining_min = (payload["exp"] - time.time()) / 60
    assert 58 <= remaining_min <= 61, f"токен діє {remaining_min:.1f} хв замість 60"


@pytest.mark.case("S-CH-7")
@pytest.mark.parametrize(
    "method,url",
    [
        ("GET", "/auth/me"),
        ("PATCH", "/auth/me"),
        ("DELETE", "/auth/me"),
        ("GET", "/moods"),
        ("POST", "/moods"),
        ("GET", "/tags"),
        ("GET", "/ai/status"),
        ("PUT", "/ai/consent"),
        ("POST", "/ai/conversations"),
    ],
)
def test_protected_endpoints_answer_401_without_token(client, method, url):
    r = client.request(method, url, json={} if method in ("POST", "PATCH", "PUT") else None)
    assert r.status_code == 401, f"{method} {url} → {r.status_code}"
    assert r.json()["error"]["code"] == "unauthorized"


@pytest.mark.case("S-CH-7")
def test_forged_and_tampered_tokens_are_rejected(client, user):
    import base64

    head, payload, sig = user.token.split(".")
    none_alg = base64.urlsafe_b64encode(b'{"alg":"none","typ":"JWT"}').rstrip(b"=").decode()
    for bad in (f"{none_alg}.{payload}.", f"{head}.{payload}.{sig[:-3]}abc", "not.a.jwt", "x"):
        r = client.get("/auth/me", headers={"Authorization": f"Bearer {bad}"})
        assert r.status_code == 401, f"токен {bad[:25]!r} → {r.status_code}"


@pytest.mark.case("S-CH-10")
@pytest.mark.parametrize("payload", ["' OR 1=1 --", "admin'--", "'; DROP TABLE users; --", '" OR ""="'])
def test_sql_injection_in_login_and_register_gives_no_server_error(client, payload):
    r1 = login(client, payload, payload)
    assert r1.status_code in (401, 422), r1.text
    r2 = client.post("/auth/register", json={**{"password": PASSWORD, "birth_date": "2000-01-01"}, "email": payload})
    assert r2.status_code == 422, r2.text
    r3 = client.post("/auth/register", json={"email": unique_email(), "password": PASSWORD, "birth_date": "2000-01-01", "first_name": payload})
    assert r3.status_code == 201 and r3.json()["first_name"] == payload  # збережено як звичайний текст
