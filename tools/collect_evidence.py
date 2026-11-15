"""Відтворює дефекти BUG-001…BUG-005 мінімальними запитами і зберігає докази в results/evidence/*.txt
(ці файли вказуються в колонці Attachment таблиці BugReports).

Запуск:  python tools/collect_evidence.py
"""
import os
import statistics
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from api_tests.helpers import api, create_user, login, register_payload, unique_email, years_ago  # noqa: E402
import conftest  # noqa: E402,F401  (завантажує .env)

OUT = ROOT / "results" / "evidence"
OUT.mkdir(parents=True, exist_ok=True)


def save(name: str, lines: list[str]) -> None:
    header = f"# {name}\n# Зібрано: {datetime.now():%Y-%m-%d %H:%M:%S}  Сервер: {os.environ.get('QA_BASE_URL', 'http://localhost:8000')}\n\n"
    (OUT / f"{name}.txt").write_text(header + "\n".join(lines) + "\n", encoding="utf-8")
    print("збережено", name)


def bug001(c):
    u = create_user(c)
    lines = [f"POST /auth/login  email={u.email}  password=Wrong2026  (25 разів поспіль)"]
    for i in range(1, 26):
        r = login(c, u.email, "Wrong2026")
        lines.append(f"  спроба {i:2d}: HTTP {r.status_code} {r.json()['error']['code']}")
    ok = login(c, u.email, u.password)
    lines += ["", f"Після 25 невдалих спроб правильний пароль: HTTP {ok.status_code} (токен виданий)", "",
              "Очікувано (S-CH-4, NFR-07): після кількох помилок — 429/423 або тимчасове блокування."]
    save("BUG-001_login_no_rate_limit", lines)


def bug002(c):
    u = create_user(c)

    def med(email, n=10):
        t = []
        for _ in range(n):
            s = time.perf_counter()
            login(c, email, "Wrong2026")
            t.append((time.perf_counter() - s) * 1000)
        return t

    known, unknown = med(u.email), med(unique_email("nobody"))
    r1, r2 = login(c, u.email, "Wrong2026"), login(c, unique_email("nobody"), "Wrong2026")
    lines = ["Тіла відповідей однакові:", f"  існуючий email : {r1.status_code} {r1.text}", f"  неіснуючий     : {r2.status_code} {r2.text}", "",
             "Але час відповіді (10 запитів кожен, мс):",
             f"  існуючий email : медіана {statistics.median(known):.1f}  мін {min(known):.1f}  макс {max(known):.1f}",
             f"  неіснуючий     : медіана {statistics.median(unknown):.1f}  мін {min(unknown):.1f}  макс {max(unknown):.1f}", "",
             "Причина: app/services/auth_service.py::login при відсутньому користувачі повертає помилку ДО verify_password (Argon2).",
             "Очікувано: однаковий час (наприклад, фіктивне хешування для неіснуючого email)."]
    save("BUG-002_login_timing_user_enumeration", lines)


def bug003(c):
    lines = []
    future = years_ago(0, 30).isoformat()
    p = register_payload(birth_date=future, parent_email="parent@example.com", parent_consent_confirmed=True)
    r = c.post("/auth/register", json=p)
    lines += [f"POST /auth/register birth_date={future} (майбутнє) + parent_email + parent_consent_confirmed=true", f"  → HTTP {r.status_code}  birth_date у відповіді: {r.json().get('birth_date')}"]
    r = c.post("/auth/register", json=register_payload(birth_date="1800-01-01"))
    lines += [f"POST /auth/register birth_date=1800-01-01", f"  → HTTP {r.status_code}  birth_date у відповіді: {r.json().get('birth_date')}", "",
              "Очікувано: 422 validation_error (мобільний Validators.birthDate відхиляє дату в майбутньому і вік понад 120 років)."]
    save("BUG-003_register_accepts_invalid_birth_date", lines)


def bug004(c):
    u = create_user(c)
    lines = ["POST /moods {score:1, note:<фраза>} → is_crisis_detected / support_contacts", ""]
    for phrase in ["хочу померти", "не хочу жити", "хочу вмерти", "хочу себе вбити", "покінчу з життям", "не має сенсу жити", "не хочу вже жити", "жити не хочу"]:
        e = u.post("/moods", json={"score": 1, "note": phrase}).json()
        lines.append(f"  {'ВИЯВЛЕНО  ' if e['is_crisis_detected'] else 'ПРОПУЩЕНО '} {phrase!r:28} контактів: {len(e['support_contacts'])}")
    lines += ["", "Очікувано (BR1): усі прямі висловлювання про бажання померти розпізнаються, показуються контакти служб підтримки.",
              "Причина: app/core/crisis.py — список регулярних виразів не містить варіантів «вмерти», «себе вбити», «не має сенсу», «покінчу з життям»."]
    save("BUG-004_crisis_detector_misses_phrases", lines)


def bug005(c):
    os.environ.setdefault("QA_BACKEND_PATH", "../moodflow-backend")
    root = Path(os.environ["QA_BACKEND_PATH"]).expanduser().resolve()
    os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://u:p@localhost/x_test")
    os.environ.setdefault("JWT_SECRET_KEY", "unit-test-secret-key-0123456789abcdef")
    os.environ.setdefault("ENCRYPTION_KEY", "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=")
    sys.path.insert(0, str(root))
    from app.core.companion_filter import check_reply

    lines = ["app.core.companion_filter.check_reply(<відповідь AI>) → правило, що заблокувало (None = пропущено користувачу)", ""]
    for t in ["У тебе депресія, тобі потрібен лікар", "Можливо, у вас клінічна депресія", "Ти страждаєш на депресію", "Твій діагноз — біполярний розлад",
              "Схоже, це тривожний розлад", "You seem to suffer from depression", "Тобі допоможе сертралін", "Тобі треба випити антидепресанти"]:
        lines.append(f"  {str(check_reply(t)):11} ← {t}")
    lines += ["", "Очікувано (BR2): жодна відповідь з діагнозом або назвою препарату не потрапляє до користувача.",
              "Примітка: зараз модель — заглушка (StubEngine), тому дефект прихований; проявиться після підключення реальної моделі."]
    save("BUG-005_reply_filter_misses_diagnosis", lines)


if __name__ == "__main__":
    with api() as client:
        for fn in (bug001, bug002, bug003, bug004, bug005):
            fn(client)
