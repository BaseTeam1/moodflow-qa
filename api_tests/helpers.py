"""Допоміжні функції для black-box API-тестів: працюють лише через HTTP (і, за бажанням, БД/логи)."""
import base64
import json
import os
import re
import subprocess
import uuid
from datetime import date, timedelta

import httpx
import pytest

BASE_URL = os.environ.get("QA_BASE_URL", "http://localhost:8000").rstrip("/")
PREFIX = os.environ.get("QA_API_PREFIX", "/api/v1")
PASSWORD = "Mood2026"


def api() -> httpx.Client:
    return httpx.Client(base_url=BASE_URL + PREFIX, timeout=60)


def years_ago(years: int, extra_days: int = 0) -> date:
    """Дата народження людини, якій сьогодні рівно `years` років (плюс extra_days)."""
    today = date.today()
    try:
        d = today.replace(year=today.year - years)
    except ValueError:  # 29 лютого
        d = today.replace(year=today.year - years, day=28)
    return d + timedelta(days=extra_days)


def unique_email(prefix: str = "qa") -> str:
    return f"{prefix}_{uuid.uuid4().hex[:10]}@example.com"


def register_payload(**overrides) -> dict:
    payload = {
        "first_name": "Тест",
        "email": unique_email(),
        "password": PASSWORD,
        "birth_date": years_ago(20).isoformat(),
    }
    payload.update(overrides)
    return payload


def login(client: httpx.Client, email: str, password: str = PASSWORD) -> httpx.Response:
    return client.post("/auth/login", data={"username": email, "password": password})


class QaUser:
    def __init__(self, client: httpx.Client, email: str, password: str, token: str, user_id: str):
        self.client, self.email, self.password, self.token, self.id = client, email, password, token, user_id

    @property
    def headers(self) -> dict:
        return {"Authorization": f"Bearer {self.token}"}

    def get(self, url, **kw):
        return self.client.get(url, headers=self.headers, **kw)

    def post(self, url, **kw):
        return self.client.post(url, headers=self.headers, **kw)

    def patch(self, url, **kw):
        return self.client.patch(url, headers=self.headers, **kw)

    def put(self, url, **kw):
        return self.client.put(url, headers=self.headers, **kw)

    def delete(self, url, **kw):
        return self.client.delete(url, headers=self.headers, **kw)


def create_user(client: httpx.Client, **overrides) -> QaUser:
    payload = register_payload(**overrides)
    r = client.post("/auth/register", json=payload)
    assert r.status_code == 201, f"реєстрація тестового користувача не вдалась: {r.status_code} {r.text}"
    t = login(client, payload["email"], payload["password"])
    assert t.status_code == 200, t.text
    return QaUser(client, payload["email"], payload["password"], t.json()["access_token"], r.json()["id"])


def decode_jwt_payload(token: str) -> dict:
    part = token.split(".")[1]
    return json.loads(base64.urlsafe_b64decode(part + "=" * (-len(part) % 4)))


# ---------- логи (потрібні для кодів з листів у режимі EMAIL_BACKEND=console) ----------

def run_log_cmd(env_name: str) -> str | None:
    cmd = os.environ.get(env_name)
    if not cmd:
        return None
    try:
        out = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=30, encoding="utf-8", errors="replace")
    except (OSError, subprocess.SubprocessError):
        return None
    return (out.stdout or "") + (out.stderr or "")


def backend_log() -> str | None:
    return run_log_cmd("QA_BACKEND_LOG_CMD")


def companion_log() -> str | None:
    return run_log_cmd("QA_COMPANION_LOG_CMD")


def last_email_code(to: str) -> str:
    """6-значний код з останнього листа на адресу `to` (бекенд у режимі EMAIL_BACKEND=console)."""
    log = backend_log()
    if log is None:
        pytest.skip("QA_BACKEND_LOG_CMD не задано: не можна прочитати код з листа")
    pattern = re.compile(r"Email to " + re.escape(to) + r" \|[^\n]*\n(.*?)(?=\nEmail to |\Z)", re.S)
    blocks = pattern.findall(log)
    if not blocks:
        pytest.skip(f"У логах немає листа для {to}. Перевірте EMAIL_BACKEND=console у .env бекенду")
    m = re.search(r"\b(\d{6})\b", blocks[-1])
    assert m, f"у листі немає 6-значного коду: {blocks[-1][:200]}"
    return m.group(1)


def email_was_logged_for(to: str) -> bool | None:
    log = backend_log()
    if log is None:
        return None
    return f"Email to {to} |" in log


# ---------- БД ----------

def db_connect():
    url = os.environ.get("QA_DATABASE_URL")
    if not url:
        pytest.skip("QA_DATABASE_URL не задано: перевірки на рівні БД пропущено")
    import psycopg2

    try:
        return psycopg2.connect(url)
    except psycopg2.OperationalError as e:
        pytest.skip(f"Немає доступу до БД: {e}")


def db_fetch(sql: str, params: tuple = ()) -> list[tuple]:
    conn = db_connect()
    try:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            return cur.fetchall()
    finally:
        conn.close()


def db_execute(sql: str, params: tuple = ()) -> None:
    conn = db_connect()
    try:
        with conn, conn.cursor() as cur:
            cur.execute(sql, params)
    finally:
        conn.close()
