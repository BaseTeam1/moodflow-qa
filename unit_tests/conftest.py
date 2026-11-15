"""Unit-тести імпортують модулі бекенду (тільки читання, код продукту не змінюється).
Шлях до клону бекенду: QA_BACKEND_PATH (див. .env.example)."""
import os
import sys
from pathlib import Path

import pytest

_path = os.environ.get("QA_BACKEND_PATH", "../moodflow-backend")
_root = Path(_path).expanduser().resolve()
if not (_root / "app").is_dir():
    pytest.exit(f"QA_BACKEND_PATH={_root} не містить папки app/. Вкажіть шлях до клону moodflow-backend.", returncode=2)

# Налаштування потрібні лише щоб модулі імпортувались; до БД unit-тести не підключаються.
os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://u:p@localhost:5432/unit_test")
os.environ.setdefault("JWT_SECRET_KEY", "unit-test-secret-key-0123456789abcdef")
os.environ.setdefault("ENCRYPTION_KEY", "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=")
sys.path.insert(0, str(_root))
