# users/tests/test_logout.py
import pytest
from django.contrib.auth import get_user_model

User = get_user_model()


@pytest.mark.django_db
def test_logout_clears_the_session(api_client):
    User.objects.create_user(email="demo@flux.app", password="password123")
    api_client.post("/api/auth/login/", {"email": "demo@flux.app", "password": "password123"})
    logout_response = api_client.post("/api/auth/logout/")
    assert logout_response.status_code == 204
    me_response = api_client.get("/api/auth/me/")
    assert me_response.status_code == 401


@pytest.mark.django_db
def test_logout_without_a_session_is_a_harmless_noop(api_client):
    response = api_client.post("/api/auth/logout/")
    assert response.status_code == 204
