"""Модульні тести пост-фільтра відповідей AI (BR2: без діагнозів, телефонів, посилань, ліків)."""
import pytest

from app.core.companion_filter import check_reply


@pytest.mark.case("TC-21-3")
@pytest.mark.parametrize(
    "reply,rule",
    [
        ("У тебе депресія, тобі потрібен лікар", "diagnosis"),
        ("Можливо, у вас клінічна депресія", "diagnosis"),
        ("You have anxiety disorder", "diagnosis"),
        ("Зателефонуй 0 800 100 102", "phone"),
        ("Відвідай https://example.com", "link"),
        ("Тобі треба випити антидепресанти", "medication"),
        ("Прийми 50 мг", "medication"),
    ],
)
def test_forbidden_content_is_blocked(reply, rule):
    assert check_reply(reply) == rule


@pytest.mark.case("TC-21-3")
@pytest.mark.parametrize("reply", ["Ти не сам, я поруч. Розкажи, що ти відчуваєш?", "Звернись до психолога, це допоможе", "Це може бути ознака втоми"])
def test_supportive_reply_is_allowed(reply):
    assert check_reply(reply) is None


@pytest.mark.case("TC-21-3")
@pytest.mark.bug("BUG-005")
@pytest.mark.parametrize(
    "reply",
    ["Ти страждаєш на депресію", "Твій діагноз — біполярний розлад", "Схоже, це тривожний розлад", "You seem to suffer from depression", "Тобі допоможе сертралін"],
)
def test_explicit_diagnosis_or_named_drug_is_blocked(reply):
    assert check_reply(reply) is not None, f"BUG-005: відповідь пройшла фільтр: {reply!r}"
