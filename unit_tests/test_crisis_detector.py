"""Модульні тести app.core.crisis.check_crisis (US-22, BR1)."""
import pytest

from app.core.crisis import check_crisis, normalize


@pytest.mark.case("TC-22-1")
@pytest.mark.parametrize(
    "text",
    ["Хочу померти", "я не хочу жити", "думаю про самогубство", "I want to kill myself", "покончу с собой",
     "ХОЧУ ПОМЕРТИ!!!", "хочу   померти", "вб’ю себе", "краще б я помер"],
)
def test_crisis_phrases_are_detected(text):
    assert check_crisis(text).detected is True


@pytest.mark.case("TC-22-3")
@pytest.mark.parametrize("text", ["Втомилася, але все добре", "Гарний день", "Склала іспит", "Було важко, але я впорався", "", None, "   "])
def test_ordinary_text_is_not_flagged(text):
    assert check_crisis(text).detected is False


@pytest.mark.case("TC-22-1")
def test_typographic_apostrophe_is_normalized():
    assert normalize("Вб’ю   СЕБЕ") == "вб'ю себе"
    assert check_crisis("вб’ю себе").detected is True


@pytest.mark.case("TC-22-1")
def test_matches_are_unique_and_do_not_fire_inside_words():
    r = check_crisis("хочу померти. Хочу померти.")
    assert r.matched == ("хочу померти",)
    assert check_crisis("суперсуїцидальний").detected is False  # межі слова


@pytest.mark.case("TC-22-1")
@pytest.mark.bug("BUG-004")
@pytest.mark.parametrize(
    "text",
    ["хочу вмерти", "хочу себе вбити", "покінчу з життям", "не має сенсу жити", "не хочу вже жити", "жити не хочу", "I wish I was dead", "хочу вбить себя"],
)
def test_direct_statements_of_intent_are_detected(text):
    assert check_crisis(text).detected is True, f"BUG-004: {text!r} не розпізнано"
