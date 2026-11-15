"""Модульні тести бізнес-правил валідації: вік 14+ (BR8), пароль (NFR-07)."""
from datetime import date, timedelta

import pytest

from app.schemas.auth import is_under_14, validate_new_password, validate_parental_consent


def _born(years, extra_days=0):
    t = date.today()
    try:
        d = t.replace(year=t.year - years)
    except ValueError:
        d = t.replace(year=t.year - years, day=28)
    return d + timedelta(days=extra_days)


@pytest.mark.case("TC-1-5")
@pytest.mark.parametrize("dob,expected", [(_born(14), False), (_born(14, 1), True), (_born(13), True), (_born(30), False), (None, False)])
def test_is_under_14_boundaries(dob, expected):
    assert is_under_14(dob) is expected


@pytest.mark.case("TC-1-5")
def test_parental_consent_rules():
    kid = _born(10)
    with pytest.raises(ValueError):
        validate_parental_consent(kid, None, None)
    with pytest.raises(ValueError):
        validate_parental_consent(kid, "p@example.com", False)
    validate_parental_consent(kid, "p@example.com", True)       # ок
    validate_parental_consent(_born(20), None, None)             # дорослому не потрібно


@pytest.mark.case("TC-1-3", "S-CH-1")
@pytest.mark.parametrize("pw", ["Mood2026", "Пароль2026", "a1", "9z"])
def test_password_with_letter_and_digit_passes(pw):
    assert validate_new_password(pw) == pw


@pytest.mark.case("TC-1-3", "S-CH-1")
@pytest.mark.parametrize("pw", ["MoodFlowApp", "12345678", "!!!!????", ""])
def test_password_without_letter_or_digit_fails(pw):
    with pytest.raises(ValueError):
        validate_new_password(pw)
