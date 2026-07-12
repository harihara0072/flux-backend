# users/tests/test_csrf.py
import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

User = get_user_model()


@pytest.mark.django_db
def test_csrf_endpoint_sets_cookie_and_returns_204(api_client):
    response = api_client.get("/api/auth/csrf/")
    assert response.status_code == 204
    assert "csrftoken" in response.cookies


@pytest.mark.django_db
def test_authenticated_post_from_frontend_origin_is_not_blocked_by_csrf():
    """
    The frontend dev server (http://localhost:5173) is a different origin
    than the backend (http://localhost:8000), so the browser sends an
    Origin header that differs from the request host on every POST/PATCH.
    Without CSRF_TRUSTED_ORIGINS listing the frontend origin, Django's CSRF
    middleware rejects the request with "Origin checking failed" even when
    a fresh, correctly-attached X-CSRFToken is present.
    """
    User.objects.create_user(email="demo@flux.app", password="password123")
    client = APIClient(enforce_csrf_checks=True)

    csrf_response = client.get("/api/auth/csrf/")
    csrf_token = csrf_response.cookies["csrftoken"].value

    login_response = client.post(
        "/api/auth/login/",
        {"email": "demo@flux.app", "password": "password123"},
        HTTP_ORIGIN="http://localhost:5173",
        HTTP_X_CSRFTOKEN=csrf_token,
    )
    assert login_response.status_code == 200

    # django.contrib.auth.login() rotates the CSRF token, so the frontend
    # must use the refreshed cookie value for subsequent requests.
    fresh_token = client.cookies["csrftoken"].value

    logout_response = client.post(
        "/api/auth/logout/",
        HTTP_ORIGIN="http://localhost:5173",
        HTTP_X_CSRFTOKEN=fresh_token,
    )
    assert logout_response.status_code == 204
