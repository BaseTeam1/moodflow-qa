# moodflow-qa

Тести якості для MoodFlow (лабораторна робота 12): API-тести, unit-тести, перевірки БД/логів, смоук-вимір продуктивності.
**Окремий репозиторій.** Код `moodflow-backend` і `moodflow-mobile` не змінюється: API-тести працюють через HTTP,
unit-тести лише *імпортують* модулі бекенду з локального клону (тільки читання).

## Що всередині

| Папка | Що | Покриває |
|---|---|---|
| `api_tests/` | black-box тести через HTTP (httpx) | US-01…04, 14, 15, 21, 22; S-CH-3…8, 10…12, 15…17, 19 |
| `unit_tests/` | модульні тести `crisis`, валідації, `crypto`, `security`, `companion_filter` | TC-1-3/1-5, TC-22-x, TC-21-3, S-CH-12/13 |
| `nfr/` | вимір часу відгуку API (NFR-02/03) → `results/nfr_performance.json` | нефункціональні вимоги |
| `tools/` | `collect_evidence.py` (докази для баг-репортів), `print_statuses.py`, `cleanup_qa_users.sql` | |
| `results/` | `run_log.txt`, `junit.xml`, `tc_results.json`, `evidence/BUG-*.txt` (результати прогону 15.11.2026) | |
| `docs/` | `MANUAL_RUN.md` — ручні перевірки на пристрої, `OBSERVATIONS.md` | |

Кожен тест позначений `@pytest.mark.case("TC-1-2", "S-CH-4")` — це ID з таблиці RTM. Тести, що відтворюють відомі дефекти, мають
`@pytest.mark.bug("BUG-00X")` і **очікувано червоні**, доки дефект не виправлено (після виправлення стануть зеленими).

## 1. Підняти застосунок локально (Windows, PowerShell)

Потрібні: Docker Desktop, Python 3.12+, Git, Flutter SDK (для мобільного клієнта й `flutter test`).

```powershell
mkdir moodflow; cd moodflow
git clone <url організації>/moodflow-backend
git clone <url організації>/moodflow-mobile
git clone <url вашого>/moodflow-qa
```

### Бекенд (повний стек у Docker: PostgreSQL + API + ML-заглушка + pgweb)

```powershell
cd moodflow-backend
copy .env.example .env
python -c "import base64,os;print(base64.b64encode(os.urandom(32)).decode())"
```

У `.env` проставте (лише локально, файл у `.gitignore` бекенду, у репозиторій не потрапить):

```
ENCRYPTION_KEY=<рядок з команди вище>
JWT_SECRET_KEY=any-long-random-string-123456789
EMAIL_BACKEND=console                 # коди з листів з'являться в docker logs; потрібно для TC-3-x, F-CH-2
COMPANION_API_KEY=qa-shared-secret-1234567890   # мінімум 16 символів
```

```powershell
docker compose up -d --build
curl http://localhost:8000/health        # {"status":"ok","db_connected":true}
```

Swagger: http://localhost:8000/docs · БД-вебінтерфейс (pgweb): http://localhost:8081

### Мобільний клієнт

```powershell
cd ..\moodflow-mobile
flutter pub get
flutter analyze
flutter test                              # dev-тести (скриншот результату — додаток до звіту)
flutter run                               # Android-емулятор бачить бекенд як 10.0.2.2:8000 (за замовчуванням)
# реальний телефон у тій самій Wi-Fi мережі (УВАГА: порт :8000 обов'язковий, у README мобільного репо його помилково немає — BUG-006):
flutter run --dart-define=API_BASE_URL=http://<IP-ноутбука>:8000/api/v1
```

## 2. Запустити тести

```powershell
cd ..\moodflow-qa
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env      # перевірте QA_BACKEND_PATH (шлях до клону moodflow-backend)
pytest -v                   # усе
pytest api_tests            # лише API
pytest unit_tests           # лише unit (бекенд навіть не потрібен)
pytest -m "not nfr"         # без вимірів продуктивності
pytest -k BUG --co -q       # показати тести, що відтворюють дефекти
python tools/print_statuses.py     # ID з RTM → статус (для перенесення в таблицю)
python tools/collect_evidence.py   # перезібрати results/evidence/BUG-*.txt
```

Для TC-21-2 (AI недоступний): `docker compose stop companion-ml` у папці бекенду, потім
`$env:QA_COMPANION_DOWN=1; pytest -k unavailable`, після цього `docker compose start companion-ml`.

Очікуваний результат на збірці від 15.11.2026: **152 passed, 22 failed** — усі 22 це тести з маркером `bug`
(BUG-001…005, див. таблицю BugReports). Якщо `QA_DATABASE_URL` / `QA_BACKEND_LOG_CMD` не задані, тести БД і логів пропускаються
(skip), а не падають.

Після прогону прибрати тестових користувачів з БД:
`docker compose exec -T postgres-db psql -U postgres -d moodflow_db < ..\moodflow-qa\tools\cleanup_qa_users.sql`

## 3. Як опублікувати цей репозиторій окремо

```powershell
cd moodflow-qa
git init -b main
git add .
git commit -m "QA: тести лабораторної 12"
# створіть порожній репозиторій moodflow-qa (в організації або у себе) і:
git remote add origin <url>
git push -u origin main
```

Чужі репозиторії (`moodflow-backend`, `moodflow-mobile`) не чіпайте: в них уже є dev-тести (`tests/`, `test/`); QA-тести тримаємо окремо,
щоб не зламати чужий CI і не змішувати відповідальність. Якщо захочете CI — workflow у `moodflow-qa` може клонувати бекенд і піднімати його в Docker.
