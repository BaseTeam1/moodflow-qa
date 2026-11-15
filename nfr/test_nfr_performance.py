"""NFR: час відгуку API (смоук-вимір). Пороги — припущення, у документах вимог не знайдено числових значень для API.
Змінюються через змінні оточення. Результати → results/nfr_performance.json"""
import json
import os
import statistics
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from api_tests.helpers import api, create_user, login

CRUD_P95_MS = float(os.environ.get("NFR_CRUD_P95_MS", "1000"))
LOGIN_P95_MS = float(os.environ.get("NFR_LOGIN_P95_MS", "1500"))
AI_MAX_S = float(os.environ.get("NFR_AI_MAX_S", "10"))  # NFR-03
OUT = Path(__file__).parent.parent / "results" / "nfr_performance.json"
_metrics: dict = {}


def _p95(xs):
    xs = sorted(xs)
    return xs[max(0, int(round(0.95 * len(xs))) - 1)]


def _measure(fn, n):
    t = []
    for _ in range(n):
        s = time.perf_counter()
        fn()
        t.append((time.perf_counter() - s) * 1000)
    return t


@pytest.fixture(scope="module", autouse=True)
def _dump():
    yield
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(_metrics, ensure_ascii=False, indent=2), encoding="utf-8")


@pytest.mark.nfr
@pytest.mark.case("NFR-02")
def test_crud_response_time_sequential():
    with api() as c:
        u = create_user(c)
        post = _measure(lambda: u.post("/moods", json={"score": 3, "note": "perf"}), 40)
        get = _measure(lambda: u.get("/moods"), 40)
    for name, t in (("POST /moods", post), ("GET /moods", get)):
        _metrics[name + " (40 послідовних)"] = {"avg_ms": round(statistics.mean(t), 1), "p95_ms": round(_p95(t), 1), "max_ms": round(max(t), 1)}
        assert _p95(t) < CRUD_P95_MS, f"{name}: p95 {_p95(t):.0f} мс > {CRUD_P95_MS:.0f} мс"


@pytest.mark.nfr
@pytest.mark.case("NFR-02")
def test_login_response_time():
    with api() as c:
        u = create_user(c)
        t = _measure(lambda: login(c, u.email, u.password), 20)
    _metrics["POST /auth/login (20 послідовних)"] = {"avg_ms": round(statistics.mean(t), 1), "p95_ms": round(_p95(t), 1), "max_ms": round(max(t), 1)}
    assert _p95(t) < LOGIN_P95_MS


@pytest.mark.nfr
@pytest.mark.case("NFR-02")
def test_list_under_10_concurrent_users():
    c = api()
    users = [create_user(c) for _ in range(10)]

    def work(u):
        out = []
        for _ in range(5):
            s = time.perf_counter()
            r = u.get("/moods")
            assert r.status_code == 200
            out.append((time.perf_counter() - s) * 1000)
        return out

    with ThreadPoolExecutor(10) as ex:
        res = [x for chunk in ex.map(work, users) for x in chunk]
    c.close()
    _metrics["GET /moods (10 паралельних користувачів × 5)"] = {"avg_ms": round(statistics.mean(res), 1), "p95_ms": round(_p95(res), 1), "max_ms": round(max(res), 1)}
    assert _p95(res) < CRUD_P95_MS


@pytest.mark.nfr
@pytest.mark.case("NFR-03", "TC-21-1")
def test_ai_reply_time():
    with api() as c:
        u = create_user(c)
        u.put("/ai/consent")
        cid = u.post("/ai/conversations").json()["id"]
        t = _measure(lambda: u.post(f"/ai/conversations/{cid}/messages", json={"content": "Як мені розслабитись?"}), 5)
    _metrics["POST /ai/.../messages (5, модель-заглушка)"] = {"avg_ms": round(statistics.mean(t), 1), "max_ms": round(max(t), 1)}
    assert max(t) / 1000 < AI_MAX_S
