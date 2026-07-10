# users/tests/test_login.py
import pytest
from django.contrib.auth import get_user_model

User = get_user_model()


@pytest.fixture
def existing_user(db):
    return User.objects.create_user(
        email="demo@flux.app",
        password="password123",
        first_name="Demo",
        last_name="User",
        date_of_birth="1994-04-17",
    )


@pytest.mark.django_db
def test_login_with_correct_credentials_succeeds(api_client, existing_user):
    response = api_client.post(
        "/api/auth/login/", {"email": "demo@flux.app", "password": "password123"}
    )
    assert response.status_code == 200
    assert response.json()["user"]["email"] == "demo@flux.app"


@pytest.mark.django_db
def test_login_with_wrong_password_fails(api_client, existing_user):
    response = api_client.post(
        "/api/auth/login/", {"email": "demo@flux.app", "password": "wrongpass"}
    )
    assert response.status_code == 400


@pytest.mark.django_db
def test_login_with_unknown_email_fails(api_client):
    response = api_client.post(
        "/api/auth/login/", {"email": "nobody@flux.app", "password": "whatever123"}
    )
    assert response.status_code == 400
