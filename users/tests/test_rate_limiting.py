# users/tests/test_rate_limiting.py
#
# NOTE on approach: DRF's `ScopedRateThrottle.THROTTLE_RATES` is bound to
# `api_settings.DEFAULT_THROTTLE_RATES` as a *class attribute* the first time
# `rest_framework.throttling` is imported (i.e. the first time any view
# using it is loaded, which happens the first time a request is routed
# through Django's URLconf in the whole test session). It is NOT re-read
# per-request. That means `@override_settings(REST_FRAMEWORK=...)` does NOT
# reliably change throttle rates in tests: if `rest_framework.throttling`
# was already imported earlier in the test session (e.g. by an unrelated
# test hitting /login/ first), the class attribute is already bound to the
# production rates and override_settings has no effect from then on -
# confirmed by this failing when run after users/tests/test_login.py but
# passing in isolation. Directly monkeypatching the class attribute is the
# deterministic fix: it works regardless of import order and is restored
# automatically by pytest's monkeypatch fixture after each test.
import pytest
from django.core.cache import cache
from rest_framework.throttling import ScopedRateThrottle

TEST_RATES = {
    "login": "2/min",
    "password_reset": "2/min",
    "google_auth": "2/min",
    "register": "2/min",
}


@pytest.fixture
def throttled(monkeypatch):
    monkeypatch.setattr(ScopedRateThrottle, "THROTTLE_RATES", TEST_RATES)
    cache.clear()
    yield
    cache.clear()


@pytest.mark.django_db
def test_login_is_rate_limited(api_client, throttled):
    payload = {"email": "nobody@flux.app", "password": "wrongpass"}
    for _ in range(2):
        response = api_client.post("/api/auth/login/", payload)
        assert response.status_code == 400
    response = api_client.post("/api/auth/login/", payload)
    assert response.status_code == 429


@pytest.mark.django_db
def test_password_reset_is_rate_limited(api_client, throttled):
    payload = {"email": "nobody@flux.app"}
    for _ in range(2):
        response = api_client.post("/api/auth/password-reset/", payload)
        assert response.status_code == 202
    response = api_client.post("/api/auth/password-reset/", payload)
    assert response.status_code == 429


@pytest.mark.django_db
def test_google_auth_is_rate_limited(api_client, throttled):
    payload = {"id_token": "not-a-real-token"}
    for _ in range(2):
        response = api_client.post("/api/auth/google/", payload)
        assert response.status_code == 400
    response = api_client.post("/api/auth/google/", payload)
    assert response.status_code == 429


@pytest.mark.django_db
def test_register_is_rate_limited(api_client, throttled):
    payload = {
        "email": "weak@flux.app",
        "password": "password1",
        "first_name": "A",
        "last_name": "B",
        "date_of_birth": "1994-04-17",
        "primary_currency": "USD",
    }
    for _ in range(2):
        response = api_client.post("/api/auth/register/", payload)
        assert response.status_code == 400
    response = api_client.post("/api/auth/register/", payload)
    assert response.status_code == 429
