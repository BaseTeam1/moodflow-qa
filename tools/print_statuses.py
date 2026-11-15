"""Друкує підсумок results/tc_results.json: ID з RTM → статус (для перенесення в таблицю)."""
import json
import sys
from pathlib import Path

f = Path(__file__).resolve().parent.parent / "results" / "tc_results.json"
d = json.loads(f.read_text(encoding="utf-8"))
print(f"Запуск: {d['finished_at']}   {d['totals']}\n")
for case, status in d["by_case"].items():
    bugs = sorted({b for t in d["tests"] if case in t["cases"] for b in t["bugs"] if t["outcome"] == "Failed"})
    print(f"{case:10} {status:8} {'  ← ' + ', '.join(bugs) if bugs else ''}")
