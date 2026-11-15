import httpx
import pytest

from api_tests.helpers import BASE_URL, api, create_user


@pytest.fixture(scope="session", autouse=True)
def _backend_is_up():
    try:
        r = httpx.get(BASE_URL + "/health", timeout=10)
    except httpx.HTTPError as e:
        pytest.exit(f"Бекенд недоступний на {BASE_URL}: {e}. Запустіть його (див. README) і повторіть.", returncode=2)
    if r.status_code != 200:
        pytest.exit(f"{BASE_URL}/health відповів {r.status_code}: {r.text}", returncode=2)


@pytest.fixture(scope="module")
def client():
    with api() as c:
        yield c


@pytest.fixture
def user(client):
    return create_user(client)


@pytest.fixture
def other_user(client):
    return create_user(client)
