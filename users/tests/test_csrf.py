# users/tests/test_csrf.py
import pytest


@pytest.mark.django_db
def test_csrf_endpoint_sets_cookie_and_returns_204(api_client):
    response = api_client.get("/api/auth/csrf/")
    assert response.status_code == 204
    assert "csrftoken" in response.cookies
