"""Спільна конфігурація: .env, збір результатів за ID з таблиці RTM.

Після кожного запуску пишемо results/tc_results.json: {"TC-1-2": "Passed", "S-CH-4": "Failed", ...}.
Звідти статуси переносяться в аркуші TCs / Чек-лист (див. tools/print_statuses.py).
"""
import json
import os
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).parent
RESULTS_DIR = ROOT / "results"


def _load_dotenv() -> None:
    env_file = ROOT / ".env"
    if not env_file.exists():
        return
    for line in env_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip())


_load_dotenv()

_records: list[dict] = []


def pytest_configure(config):
    config._qa_started = time.time()


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    rep = outcome.get_result()
    is_final = rep.when == "call" or (rep.when == "setup" and (rep.skipped or rep.failed))
    if not is_final:
        return
    cases: list[str] = []
    for m in item.iter_markers("case"):
        cases.extend(m.args)
    bugs: list[str] = []
    for m in item.iter_markers("bug"):
        bugs.extend(m.args)
    status = {"passed": "Passed", "failed": "Failed", "skipped": "Skipped"}[rep.outcome]
    _records.append(
        {
            "test": item.nodeid,
            "outcome": status,
            "duration_s": round(rep.duration, 3),
            "cases": cases,
            "bugs": bugs,
            "reason": (str(rep.longrepr)[-300:] if rep.failed else (rep.longrepr[2] if rep.skipped else "")),
        }
    )


def pytest_sessionfinish(session, exitstatus):
    if not _records:
        return
    RESULTS_DIR.mkdir(exist_ok=True)
    by_case: dict[str, list[str]] = {}
    for r in _records:
        for c in r["cases"]:
            by_case.setdefault(c, []).append(r["outcome"])
    summary = {}
    for case, outcomes in by_case.items():
        real = [o for o in outcomes if o != "Skipped"]
        if not real:
            summary[case] = "Skipped"
        elif "Failed" in real:
            summary[case] = "Failed"
        else:
            summary[case] = "Passed"
    payload = {
        "finished_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "totals": {k: sum(1 for r in _records if r["outcome"] == k) for k in ("Passed", "Failed", "Skipped")},
        "by_case": dict(sorted(summary.items())),
        "tests": _records,
    }
    (RESULTS_DIR / "tc_results.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
