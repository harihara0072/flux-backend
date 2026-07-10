# Auth Session Migration Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Move flux-backend's auth from JWT-bearer tokens to httpOnly-cookie sessions to
match flux-frontend's already-built `useAuth` contract, introduce a split `User`/
`UserProfile` model, and implement the full `/api/auth/` endpoint surface (register, login,
me, logout, google, password-reset) from scratch.

**Architecture:** Django's session framework (httpOnly `sessionid` cookie) becomes the
primary auth mechanism for the endpoints below; the existing `simplejwt` `token/`/
`token/refresh/` endpoints are left untouched for a future mobile client.
`DEFAULT_AUTHENTICATION_CLASSES` tries `SessionAuthentication` then `JWTAuthentication`, so
both coexist without interfering. `AUTH_USER_MODEL` becomes `users.User` (extends
`AbstractUser`, email-only login, plus `date_of_birth`/`primary_currency`), paired with a
`UserProfile` (`OneToOne`) holding settings-page fields (`country`, `phone_number`,
`timezone`, `avatar_url`) that don't exist yet on the frontend but are being modeled now.

**Tech Stack:** Django 4.2, Django REST Framework, PostgreSQL 16, `djangorestframework-simplejwt`
(kept, for future mobile), `django-cors-headers`, `python-decouple`, Poetry, `pytest-django`,
`google-auth` (new).

**Design doc:** `docs/superpowers/specs/2026-07-10-auth-session-migration-design.md`

## Global Constraints

- URL prefix for all new endpoints: `/api/auth/...` — no `/v1/` (dropped to match
  flux-frontend's `apiClient` baseURL `/api` and its MSW mock paths exactly).
- Existing `simplejwt` endpoints (`/api/auth/token/`, `/api/auth/token/refresh/`) move under
  the new prefix unchanged in behavior — reserved for a future mobile client, not modified
  by this plan beyond the URL prefix drop.
- `UserSerializer.id` MUST serialize as a string (`serializers.CharField(read_only=True)`,
  not DRF's default integer PK) — flux-frontend's `AuthUser.id` is typed `string`; the
  default integer serialization would be a silent type mismatch with the already-shipped
  frontend contract.
- Login identifier is email, not username: `User.username = None`, `USERNAME_FIELD = 'email'`,
  a custom `UserManager` — required because none of the frontend's request bodies
  (register/login/google) include a username field at all.
- Response body shape for errors does NOT need to match any specific `{detail: ...}` format
  except where this plan explicitly shows one — flux-frontend only branches on HTTP status
  code (400/401/etc.) in its `isAxiosError` checks, never reads error response body content.
  Don't over-engineer custom error serializers beyond what's shown in each task.
- `EMAIL_BACKEND = 'django.core.mail.backends.console.EmailBackend'` — no real SMTP
  provider or Celery this pass; password-reset links are logged to the console.
- A `GET /api/auth/csrf/` endpoint (`@ensure_csrf_cookie`) is added to seed the CSRF cookie —
  a pure JSON API doesn't otherwise plant one automatically, and this is a prerequisite for
  the (separate, frontend-side, NOT part of this plan) CSRF-interceptor follow-up already
  noted in the design doc.
- DRF's test `APIClient` has CSRF enforcement disabled by default — none of this plan's
  automated tests need to simulate the CSRF handshake; that's a real-browser concern only.
- Before running any task's tests, ensure Postgres is up: `docker compose up -d db`.
- Git: this repo's own workflow (`flux-backend/CLAUDE.md`) — never commit to `main`; this
  work happens on `feature/auth-session-migration` (already created and checked out); PR
  title prefix `[Backend]`; never merge your own PR.

---

## Task 1: pytest-django test infrastructure

**Files:**
- Modify: `pyproject.toml`
- Create: `conftest.py` (repo root)
- Delete: `users/tests.py`
- Create: `users/tests/__init__.py`

**Interfaces:**
- Produces: an `api_client` pytest fixture (`rest_framework.test.APIClient`) available to
  every test in every later task via `conftest.py`.

- [ ] **Step 1: Add pytest dependencies via Poetry**

Run:
```bash
poetry add pytest pytest-django pytest-cov --group dev
poetry add google-auth
```
Expected: `pyproject.toml` and `poetry.lock` updated, no errors.

- [ ] **Step 2: Configure pytest to use Django settings**

Add this section to `pyproject.toml` (anywhere after the `[build-system]` table):

```toml
[tool.pytest.ini_options]
DJANGO_SETTINGS_MODULE = "flux_core.settings"
python_files = ["test_*.py", "tests.py"]
```

- [ ] **Step 3: Create the shared `api_client` fixture**

```python
# conftest.py
import pytest
from rest_framework.test import APIClient


@pytest.fixture
def api_client():
    return APIClient()
```

- [ ] **Step 4: Replace the empty `users/tests.py` stub with a package**

```bash
rm users/tests.py
mkdir -p users/tests
touch users/tests/__init__.py
```

- [ ] **Step 5: Write a smoke test to verify the setup works**

```python
# users/tests/test_smoke.py
import pytest
from django.contrib.auth import get_user_model

User = get_user_model()


@pytest.mark.django_db
def test_database_is_reachable():
    assert User.objects.count() == 0
```

- [ ] **Step 6: Run it**

Ensure Postgres is up first: `docker compose up -d db`

Run: `poetry run pytest users/tests/test_smoke.py -v`
Expected: `1 passed` (this runs against Django's *default* user model for now — Task 2
introduces the custom one; this test uses `get_user_model()` so it keeps working unchanged
after that swap).

- [ ] **Step 7: Commit**

```bash
git add pyproject.toml poetry.lock conftest.py users/tests.py users/tests/
git commit -m "test: add pytest-django infrastructure"
```

---

## Task 2: Custom `User`/`UserProfile` models, migration reset

**Files:**
- Create: `users/managers.py`
- Modify: `users/models.py`
- Modify: `users/apps.py`
- Create: `users/signals.py`
- Modify: `users/admin.py`
- Modify: `flux_core/settings.py` (add `AUTH_USER_MODEL`)
- Delete: `budgeting/migrations/0001_initial.py`
- Test: `users/tests/test_models.py`

**Interfaces:**
- Produces: `User` model (fields: `email` (unique, `USERNAME_FIELD`), `first_name`,
  `last_name`, `date_of_birth: DateField|null`, `primary_currency: 'USD'|'CAD'`, plus
  `AbstractUser`'s built-ins minus `username`). `UserProfile` model (`OneToOne` to `User`
  via `related_name='profile'`, fields: `country`, `phone_number`, `timezone`,
  `avatar_url`, all nullable). A `UserProfile` row is auto-created via `post_save` signal
  whenever a `User` is created — `request.user.profile` is always safe to access.
- Consumed by: every later task's serializers/views, and by `budgeting`'s existing
  `settings.AUTH_USER_MODEL`-based FKs (no changes needed there — it already uses the
  indirection correctly).

- [ ] **Step 1: Write the failing test**

```python
# users/tests/test_models.py
import pytest
from django.contrib.auth import get_user_model
from django.db import IntegrityError

User = get_user_model()


@pytest.mark.django_db
def test_creating_a_user_auto_creates_a_profile():
    user = User.objects.create_user(email="ada@example.com", password="testpass123")
    assert hasattr(user, "profile")
    assert user.profile.country is None


@pytest.mark.django_db
def test_email_must_be_unique():
    User.objects.create_user(email="dup@example.com", password="testpass123")
    with pytest.raises(IntegrityError):
        User.objects.create_user(email="dup@example.com", password="testpass456")


@pytest.mark.django_db
def test_user_str_is_email():
    user = User.objects.create_user(email="ada@example.com", password="testpass123")
    assert str(user) == "ada@example.com"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `poetry run pytest users/tests/test_models.py -v`
Expected: FAIL — `TypeError: create_user() missing 1 required positional argument` (the
default `UserManager` expects `username` first; our custom manager doesn't exist yet).

- [ ] **Step 3: Write the custom user manager**

```python
# users/managers.py
from django.contrib.auth.base_user import BaseUserManager


class UserManager(BaseUserManager):
    use_in_migrations = True

    def _create_user(self, email, password, **extra_fields):
        if not email:
            raise ValueError("An email address is required.")
        email = self.normalize_email(email)
        user = self.model(email=email, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_user(self, email, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", False)
        extra_fields.setdefault("is_superuser", False)
        return self._create_user(email, password, **extra_fields)

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        if extra_fields.get("is_staff") is not True:
            raise ValueError("Superuser must have is_staff=True.")
        if extra_fields.get("is_superuser") is not True:
            raise ValueError("Superuser must have is_superuser=True.")
        return self._create_user(email, password, **extra_fields)
```

- [ ] **Step 4: Write the `User` and `UserProfile` models**

```python
# users/models.py
from django.contrib.auth.models import AbstractUser
from django.db import models

from .managers import UserManager


class User(AbstractUser):
    username = None
    email = models.EmailField(unique=True)
    date_of_birth = models.DateField(null=True, blank=True)
    primary_currency = models.CharField(
        max_length=3,
        choices=[("USD", "USD"), ("CAD", "CAD")],
        default="USD",
    )

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = []

    objects = UserManager()

    def __str__(self):
        return self.email


class UserProfile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="profile")
    country = models.CharField(max_length=2, null=True, blank=True)
    phone_number = models.CharField(max_length=20, null=True, blank=True)
    timezone = models.CharField(max_length=64, null=True, blank=True)
    avatar_url = models.URLField(null=True, blank=True)

    def __str__(self):
        return f"Profile<{self.user.email}>"
```

- [ ] **Step 5: Write the auto-create-profile signal**

```python
# users/signals.py
from django.conf import settings
from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import UserProfile


@receiver(post_save, sender=settings.AUTH_USER_MODEL)
def create_user_profile(sender, instance, created, **kwargs):
    if created:
        UserProfile.objects.get_or_create(user=instance)
```

- [ ] **Step 6: Wire the signal into app startup**

```python
# users/apps.py
from django.apps import AppConfig


class UsersConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "users"

    def ready(self):
        import users.signals  # noqa: F401
```

- [ ] **Step 7: Adapt the admin site for the custom user model**

```python
# users/admin.py
from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from .models import User, UserProfile


class UserAdmin(BaseUserAdmin):
    ordering = ["email"]
    list_display = ["email", "first_name", "last_name", "is_staff"]
    fieldsets = (
        (None, {"fields": ("email", "password")}),
        ("Personal info", {"fields": ("first_name", "last_name", "date_of_birth", "primary_currency")}),
        ("Permissions", {"fields": ("is_active", "is_staff", "is_superuser", "groups", "user_permissions")}),
        ("Important dates", {"fields": ("last_login", "date_joined")}),
    )
    add_fieldsets = (
        (None, {
            "classes": ("wide",),
            "fields": ("email", "password1", "password2"),
        }),
    )
    search_fields = ["email", "first_name", "last_name"]


admin.site.register(User, UserAdmin)
admin.site.register(UserProfile)
```

- [ ] **Step 8: Set `AUTH_USER_MODEL`**

In `flux_core/settings.py`, add this line immediately after the `DATABASES = {...}` block
(before the `# Password validation` comment):

```python
AUTH_USER_MODEL = "users.User"
```

- [ ] **Step 9: Delete the stale `budgeting` migration**

`budgeting/migrations/0001_initial.py` was generated against the default `auth.User` model
and its swappable-model dependency is now inconsistent with `AUTH_USER_MODEL`. Delete it
(keep `budgeting/migrations/__init__.py`):

```bash
rm budgeting/migrations/0001_initial.py
```

- [ ] **Step 10: Regenerate migrations from scratch**

```bash
poetry run python manage.py makemigrations users
poetry run python manage.py makemigrations budgeting
```
Expected: `users/migrations/0001_initial.py` created (defines `User`, `UserProfile`);
`budgeting/migrations/0001_initial.py` recreated, now depending on `users.User`.

- [ ] **Step 11: Reset the local dev database**

The existing dev Postgres has stale migration bookkeeping (`django_migrations` table
references the old `budgeting.0001_initial` under the old user model) — a clean reset is
required, not just re-running `migrate`:

```bash
docker compose down -v
docker compose up -d db
```
Expected: fresh, empty Postgres container (old volume removed).

- [ ] **Step 12: Apply migrations**

```bash
poetry run python manage.py migrate
```
Expected: every migration applies cleanly, ending in `Applying users.0001_initial... OK`
and `Applying budgeting.0001_initial... OK`, no errors.

- [ ] **Step 13: Run tests to verify they pass**

Run: `poetry run pytest users/tests/test_models.py -v`
Expected: `3 passed`

- [ ] **Step 14: Run the full suite to confirm no regressions**

Run: `poetry run pytest -v`
Expected: `4 passed` (3 new + Task 1's smoke test, which still passes unchanged since it
uses `get_user_model()`).

- [ ] **Step 15: Commit**

```bash
git add users/managers.py users/models.py users/apps.py users/signals.py users/admin.py \
  flux_core/settings.py users/migrations/ budgeting/migrations/ users/tests/test_models.py
git commit -m "feat: introduce custom User/UserProfile models, reset migrations"
```

---

## Task 3: CSRF-seeding endpoint, hybrid auth settings, Register endpoint

**Files:**
- Modify: `flux_core/settings.py`
- Modify: `flux_core/urls.py`
- Modify: `users/serializers.py`
- Modify: `users/views.py`
- Modify: `users/urls.py`
- Test: `users/tests/test_register.py`
- Test: `users/tests/test_csrf.py`

**Interfaces:**
- Consumes: `User` model, `UserManager` (Task 2).
- Produces: `UserSerializer` (fields: `id: str`, `email`, `first_name`, `last_name`,
  `date_of_birth`, `primary_currency`, `profile: {country, phone_number, timezone,
  avatar_url}`) — consumed by every later task's views. `RegisterSerializer`. Endpoints:
  `GET /api/auth/csrf/` → `204`, `POST /api/auth/register/` → `200 {user}` or
  `400 {...validation errors}`.

- [ ] **Step 1: Write the failing tests**

```python
# users/tests/test_csrf.py
import pytest


@pytest.mark.django_db
def test_csrf_endpoint_sets_cookie_and_returns_204(api_client):
    response = api_client.get("/api/auth/csrf/")
    assert response.status_code == 204
    assert "csrftoken" in response.cookies
```

```python
# users/tests/test_register.py
import pytest
from django.contrib.auth import get_user_model

User = get_user_model()


@pytest.mark.django_db
def test_register_creates_user_and_returns_it(api_client):
    payload = {
        "email": "new@flux.app",
        "password": "Sup3r$ecure!",
        "first_name": "Ada",
        "last_name": "Lovelace",
        "date_of_birth": "1994-04-17",
        "primary_currency": "USD",
    }
    response = api_client.post("/api/auth/register/", payload)
    assert response.status_code == 200
    body = response.json()
    assert isinstance(body["user"]["id"], str)
    assert body["user"]["email"] == "new@flux.app"
    assert body["user"]["date_of_birth"] == "1994-04-17"
    assert body["user"]["profile"]["country"] is None
    assert User.objects.filter(email="new@flux.app").exists()


@pytest.mark.django_db
def test_register_rejects_duplicate_email(api_client):
    payload = {
        "email": "dup@flux.app",
        "password": "Sup3r$ecure!",
        "first_name": "A",
        "last_name": "B",
        "date_of_birth": "1994-04-17",
        "primary_currency": "USD",
    }
    api_client.post("/api/auth/register/", payload)
    response = api_client.post("/api/auth/register/", payload)
    assert response.status_code == 400
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `poetry run pytest users/tests/test_csrf.py users/tests/test_register.py -v`
Expected: FAIL — `404` (no such URL) for both; `users.urls` has no `csrf/`/`register/`
paths pointing at real views yet (register currently returns `{"message": ...}` under the
old `/api/v1/auth/` prefix, not `/api/auth/`).

- [ ] **Step 3: Update settings — hybrid auth, CORS, CSRF, email backend**

In `flux_core/settings.py`, replace the `CORS_ALLOWED_ORIGINS` list:

```python
CORS_ALLOWED_ORIGINS = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
]
CORS_ALLOW_CREDENTIALS = True
```

Replace the `REST_FRAMEWORK` block:

```python
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": (
        "rest_framework.authentication.SessionAuthentication",
        "rest_framework_simplejwt.authentication.JWTAuthentication",
    ),
    "DEFAULT_PERMISSION_CLASSES": (
        "rest_framework.permissions.IsAuthenticated",
    ),
}
```

Add these two new settings (anywhere after `REST_FRAMEWORK`):

```python
SESSION_COOKIE_SAMESITE = "Lax"
EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"
```

- [ ] **Step 4: Drop the `/v1/` URL prefix**

```python
# flux_core/urls.py
from django.contrib import admin
from django.urls import path, include
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

urlpatterns = [
    path('admin/', admin.site.urls),

    # Session-cookie auth endpoints (web client)
    path('api/auth/', include('users.urls')),

    # JWT bearer-token endpoints (reserved for a future mobile client)
    path('api/auth/token/', TokenObtainPairView.as_view(), name='token_obtain_pair'),
    path('api/auth/token/refresh/', TokenRefreshView.as_view(), name='token_refresh'),

    path('api/budget/', include('budgeting.urls')),
]
```

- [ ] **Step 5: Write the serializers**

```python
# users/serializers.py
from django.contrib.auth import get_user_model
from rest_framework import serializers

User = get_user_model()


class UserProfileSerializer(serializers.Serializer):
    country = serializers.CharField(max_length=2, required=False, allow_null=True)
    phone_number = serializers.CharField(max_length=20, required=False, allow_null=True)
    timezone = serializers.CharField(max_length=64, required=False, allow_null=True)
    avatar_url = serializers.URLField(required=False, allow_null=True)


class UserSerializer(serializers.ModelSerializer):
    id = serializers.CharField(read_only=True)
    profile = UserProfileSerializer(read_only=True)

    class Meta:
        model = User
        fields = [
            "id", "email", "first_name", "last_name",
            "date_of_birth", "primary_currency", "profile",
        ]


class RegisterSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, min_length=8)

    class Meta:
        model = User
        fields = [
            "email", "password", "first_name", "last_name",
            "date_of_birth", "primary_currency",
        ]

    def create(self, validated_data):
        return User.objects.create_user(**validated_data)
```

- [ ] **Step 6: Write the CSRF and Register views**

```python
# users/views.py
from django.contrib.auth import login
from django.middleware.csrf import get_token
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import ensure_csrf_cookie
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from .serializers import RegisterSerializer, UserSerializer


@method_decorator(ensure_csrf_cookie, name="dispatch")
class CsrfView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        get_token(request)
        return Response(status=status.HTTP_204_NO_CONTENT)


class RegisterView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        user = serializer.save()
        login(request, user)
        return Response({"user": UserSerializer(user).data}, status=status.HTTP_200_OK)
```

- [ ] **Step 7: Wire the URLs**

```python
# users/urls.py
from django.urls import path

from .views import CsrfView, RegisterView

urlpatterns = [
    path("csrf/", CsrfView.as_view(), name="csrf"),
    path("register/", RegisterView.as_view(), name="register"),
]
```

- [ ] **Step 8: Run tests to verify they pass**

Run: `poetry run pytest users/tests/test_csrf.py users/tests/test_register.py -v`
Expected: `3 passed`

- [ ] **Step 9: Run the full suite**

Run: `poetry run pytest -v`
Expected: `7 passed`

- [ ] **Step 10: Commit**

```bash
git add flux_core/settings.py flux_core/urls.py users/serializers.py users/views.py \
  users/urls.py users/tests/test_csrf.py users/tests/test_register.py
git commit -m "feat: add CSRF-seed and register endpoints, switch to hybrid session/JWT auth"
```

---

## Task 4: Login endpoint

**Files:**
- Modify: `users/views.py`
- Modify: `users/urls.py`
- Test: `users/tests/test_login.py`

**Interfaces:**
- Consumes: `UserSerializer` (Task 3).
- Produces: `POST /api/auth/login/` → `200 {user}` (sets session cookie) or
  `400 {detail}` on invalid credentials.

- [ ] **Step 1: Write the failing tests**

```python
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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `poetry run pytest users/tests/test_login.py -v`
Expected: FAIL — `404` (no `/api/auth/login/` route yet).

- [ ] **Step 3: Write the login view**

Add to `users/views.py` (append, don't remove existing content):

```python
from django.contrib.auth import authenticate


class LoginView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        email = request.data.get("email")
        password = request.data.get("password")
        user = authenticate(request, email=email, password=password)
        if user is None:
            return Response({"detail": "Invalid credentials"}, status=status.HTTP_400_BAD_REQUEST)
        login(request, user)
        return Response({"user": UserSerializer(user).data}, status=status.HTTP_200_OK)
```

(`authenticate(request, email=..., password=...)` works with no custom auth backend needed —
Django's built-in `ModelBackend` looks up `kwargs.get(UserModel.USERNAME_FIELD)`, and
`USERNAME_FIELD = "email"` on our custom `User` model, from Task 2.)

- [ ] **Step 4: Wire the URL**

```python
# users/urls.py
from django.urls import path

from .views import CsrfView, LoginView, RegisterView

urlpatterns = [
    path("csrf/", CsrfView.as_view(), name="csrf"),
    path("register/", RegisterView.as_view(), name="register"),
    path("login/", LoginView.as_view(), name="login"),
]
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `poetry run pytest users/tests/test_login.py -v`
Expected: `3 passed`

- [ ] **Step 6: Run the full suite**

Run: `poetry run pytest -v`
Expected: `10 passed`

- [ ] **Step 7: Commit**

```bash
git add users/views.py users/urls.py users/tests/test_login.py
git commit -m "feat: add login endpoint"
```

---

## Task 5: `GET`/`PATCH /me/` endpoint

**Files:**
- Modify: `users/serializers.py`
- Modify: `users/views.py`
- Modify: `users/urls.py`
- Test: `users/tests/test_me.py`

**Interfaces:**
- Consumes: `UserSerializer` (Task 3).
- Produces: `MeUpdateSerializer`. `GET /api/auth/me/` → `200 {user}` or `401`.
  `PATCH /api/auth/me/` → `200 {user}` (accepts any subset of `date_of_birth`,
  `primary_currency`, `country`, `phone_number`, `timezone`, `avatar_url`) or `401`.

- [ ] **Step 1: Write the failing tests**

```python
# users/tests/test_me.py
import pytest
from django.contrib.auth import get_user_model

User = get_user_model()


@pytest.mark.django_db
def test_me_requires_authentication(api_client):
    response = api_client.get("/api/auth/me/")
    assert response.status_code == 401


@pytest.mark.django_db
def test_me_returns_current_user_after_login(api_client):
    User.objects.create_user(email="demo@flux.app", password="password123")
    api_client.post("/api/auth/login/", {"email": "demo@flux.app", "password": "password123"})
    response = api_client.get("/api/auth/me/")
    assert response.status_code == 200
    assert response.json()["user"]["email"] == "demo@flux.app"


@pytest.mark.django_db
def test_patch_me_updates_core_and_profile_fields(api_client):
    User.objects.create_user(email="new@flux.app", password="password123")
    api_client.post("/api/auth/login/", {"email": "new@flux.app", "password": "password123"})
    response = api_client.patch(
        "/api/auth/me/",
        {"date_of_birth": "1994-04-17", "primary_currency": "CAD", "timezone": "America/Toronto"},
    )
    assert response.status_code == 200
    body = response.json()["user"]
    assert body["date_of_birth"] == "1994-04-17"
    assert body["primary_currency"] == "CAD"
    assert body["profile"]["timezone"] == "America/Toronto"


@pytest.mark.django_db
def test_patch_me_requires_authentication(api_client):
    response = api_client.patch("/api/auth/me/", {"date_of_birth": "1994-04-17"})
    assert response.status_code == 401
```

- [ ] **Step 2: Run test to verify it fails**

Run: `poetry run pytest users/tests/test_me.py -v`
Expected: FAIL — `404` (no `/api/auth/me/` route yet).

- [ ] **Step 3: Write the update serializer**

Add to `users/serializers.py` (append):

```python
class MeUpdateSerializer(serializers.ModelSerializer):
    country = serializers.CharField(source="profile.country", max_length=2, required=False, allow_null=True)
    phone_number = serializers.CharField(source="profile.phone_number", max_length=20, required=False, allow_null=True)
    timezone = serializers.CharField(source="profile.timezone", max_length=64, required=False, allow_null=True)
    avatar_url = serializers.URLField(source="profile.avatar_url", required=False, allow_null=True)

    class Meta:
        model = User
        fields = ["date_of_birth", "primary_currency", "country", "phone_number", "timezone", "avatar_url"]

    def update(self, instance, validated_data):
        profile_data = validated_data.pop("profile", {})
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        instance.save()
        if profile_data:
            for attr, value in profile_data.items():
                setattr(instance.profile, attr, value)
            instance.profile.save()
        return instance
```

- [ ] **Step 4: Write the Me view**

Add to `users/views.py` (append):

```python
from rest_framework.permissions import IsAuthenticated

from .serializers import MeUpdateSerializer


class MeView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response({"user": UserSerializer(request.user).data})

    def patch(self, request):
        serializer = MeUpdateSerializer(request.user, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        return Response({"user": UserSerializer(user).data})
```

- [ ] **Step 5: Wire the URL**

```python
# users/urls.py
from django.urls import path

from .views import CsrfView, LoginView, MeView, RegisterView

urlpatterns = [
    path("csrf/", CsrfView.as_view(), name="csrf"),
    path("register/", RegisterView.as_view(), name="register"),
    path("login/", LoginView.as_view(), name="login"),
    path("me/", MeView.as_view(), name="me"),
]
```

- [ ] **Step 6: Run tests to verify they pass**

Run: `poetry run pytest users/tests/test_me.py -v`
Expected: `4 passed`

- [ ] **Step 7: Run the full suite**

Run: `poetry run pytest -v`
Expected: `14 passed`

- [ ] **Step 8: Commit**

```bash
git add users/serializers.py users/views.py users/urls.py users/tests/test_me.py
git commit -m "feat: add GET/PATCH /me/ endpoint"
```

---

## Task 6: Logout endpoint

**Files:**
- Modify: `users/views.py`
- Modify: `users/urls.py`
- Test: `users/tests/test_logout.py`

**Interfaces:**
- Produces: `POST /api/auth/logout/` → `204` always (idempotent — safe to call even if
  no session exists).

- [ ] **Step 1: Write the failing tests**

```python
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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `poetry run pytest users/tests/test_logout.py -v`
Expected: FAIL — `404` (no `/api/auth/logout/` route yet).

- [ ] **Step 3: Write the logout view**

Add to `users/views.py` (append):

```python
from django.contrib.auth import logout


class LogoutView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        logout(request)
        return Response(status=status.HTTP_204_NO_CONTENT)
```

- [ ] **Step 4: Wire the URL**

```python
# users/urls.py
from django.urls import path

from .views import CsrfView, LoginView, LogoutView, MeView, RegisterView

urlpatterns = [
    path("csrf/", CsrfView.as_view(), name="csrf"),
    path("register/", RegisterView.as_view(), name="register"),
    path("login/", LoginView.as_view(), name="login"),
    path("me/", MeView.as_view(), name="me"),
    path("logout/", LogoutView.as_view(), name="logout"),
]
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `poetry run pytest users/tests/test_logout.py -v`
Expected: `2 passed`

- [ ] **Step 6: Run the full suite**

Run: `poetry run pytest -v`
Expected: `16 passed`

- [ ] **Step 7: Commit**

```bash
git add users/views.py users/urls.py users/tests/test_logout.py
git commit -m "feat: add logout endpoint"
```

---

## Task 7: Google sign-in endpoint

**Files:**
- Modify: `flux_core/settings.py`
- Modify: `users/views.py`
- Modify: `users/urls.py`
- Test: `users/tests/test_google.py`

**Interfaces:**
- Produces: `POST /api/auth/google/` → `200 {user, is_new_user}` or `400 {detail}` on an
  invalid Google ID token. `is_new_user` is `True` iff `date_of_birth` is still `null`
  after find-or-create — the same definition flux-frontend's `needsOnboarding` already
  uses (Task 9 of the frontend's auth build), so both sides agree on what "needs
  onboarding" means without duplicating the rule.

- [ ] **Step 1: Add the Google OAuth client ID setting**

Add to `flux_core/settings.py` (anywhere after `EMAIL_BACKEND`):

```python
GOOGLE_OAUTH_CLIENT_ID = config("GOOGLE_OAUTH_CLIENT_ID", default="")
```

Add a placeholder to your local `.env` (this file is not committed to git):
```
GOOGLE_OAUTH_CLIENT_ID=
```
(Real value isn't needed for the automated tests below, which mock token verification
entirely — only needed when actually testing against real Google Sign-In later.)

- [ ] **Step 2: Write the failing tests**

```python
# users/tests/test_google.py
from unittest.mock import patch

import pytest
from django.contrib.auth import get_user_model

User = get_user_model()


@pytest.mark.django_db
@patch("users.views.google_id_token.verify_oauth2_token")
def test_google_login_creates_a_new_user(mock_verify, api_client):
    mock_verify.return_value = {
        "email": "newgoogleuser@example.com",
        "given_name": "New",
        "family_name": "User",
        "picture": "https://example.com/pic.jpg",
    }
    response = api_client.post("/api/auth/google/", {"id_token": "fake-token"})
    assert response.status_code == 200
    body = response.json()
    assert body["is_new_user"] is True
    assert body["user"]["email"] == "newgoogleuser@example.com"
    user = User.objects.get(email="newgoogleuser@example.com")
    assert user.profile.avatar_url == "https://example.com/pic.jpg"
    assert user.date_of_birth is None


@pytest.mark.django_db
@patch("users.views.google_id_token.verify_oauth2_token")
def test_google_login_for_an_already_onboarded_user_is_not_new(mock_verify, api_client):
    User.objects.create_user(
        email="existing@example.com", password="irrelevant123", date_of_birth="1990-01-01"
    )
    mock_verify.return_value = {"email": "existing@example.com", "given_name": "E", "family_name": "U"}
    response = api_client.post("/api/auth/google/", {"id_token": "fake-token"})
    assert response.status_code == 200
    assert response.json()["is_new_user"] is False


@pytest.mark.django_db
@patch("users.views.google_id_token.verify_oauth2_token")
def test_google_login_with_an_invalid_token_fails(mock_verify, api_client):
    mock_verify.side_effect = ValueError("bad token")
    response = api_client.post("/api/auth/google/", {"id_token": "fake-token"})
    assert response.status_code == 400
```

- [ ] **Step 3: Run test to verify it fails**

Run: `poetry run pytest users/tests/test_google.py -v`
Expected: FAIL — `404` (no `/api/auth/google/` route yet).

- [ ] **Step 4: Write the Google auth view**

Add these imports to the top of `users/views.py`, alongside the existing ones (this is the
first task that needs direct access to the `User` model in this file — Tasks 3-6 only
needed `UserSerializer`/`authenticate`/`login`/`logout`):

```python
from django.conf import settings
from django.contrib.auth import get_user_model
from google.auth.transport import requests as google_requests
from google.oauth2 import id_token as google_id_token

from .models import UserProfile

User = get_user_model()
```

Then append the view itself:

```python
class GoogleAuthView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        id_token_str = request.data.get("id_token")
        if not id_token_str:
            return Response({"detail": "id_token is required"}, status=status.HTTP_400_BAD_REQUEST)
        try:
            idinfo = google_id_token.verify_oauth2_token(
                id_token_str, google_requests.Request(), settings.GOOGLE_OAUTH_CLIENT_ID
            )
        except ValueError:
            return Response({"detail": "Invalid Google token"}, status=status.HTTP_400_BAD_REQUEST)

        email = idinfo["email"]
        user, created = User.objects.get_or_create(
            email=email,
            defaults={
                "first_name": idinfo.get("given_name", ""),
                "last_name": idinfo.get("family_name", ""),
            },
        )
        if created:
            user.set_unusable_password()
            user.save(update_fields=["password"])
            if idinfo.get("picture"):
                UserProfile.objects.filter(user=user).update(avatar_url=idinfo["picture"])

        login(request, user)
        is_new_user = user.date_of_birth is None
        return Response(
            {"user": UserSerializer(user).data, "is_new_user": is_new_user},
            status=status.HTTP_200_OK,
        )
```

- [ ] **Step 5: Wire the URL**

```python
# users/urls.py
from django.urls import path

from .views import CsrfView, GoogleAuthView, LoginView, LogoutView, MeView, RegisterView

urlpatterns = [
    path("csrf/", CsrfView.as_view(), name="csrf"),
    path("register/", RegisterView.as_view(), name="register"),
    path("login/", LoginView.as_view(), name="login"),
    path("me/", MeView.as_view(), name="me"),
    path("logout/", LogoutView.as_view(), name="logout"),
    path("google/", GoogleAuthView.as_view(), name="google"),
]
```

- [ ] **Step 6: Run tests to verify they pass**

Run: `poetry run pytest users/tests/test_google.py -v`
Expected: `3 passed`

- [ ] **Step 7: Run the full suite**

Run: `poetry run pytest -v`
Expected: `19 passed`

- [ ] **Step 8: Commit**

```bash
git add flux_core/settings.py users/views.py users/urls.py users/tests/test_google.py
git commit -m "feat: add Google sign-in endpoint"
```

---

## Task 8: Password reset request + confirm endpoints

**Files:**
- Modify: `users/views.py`
- Modify: `users/urls.py`
- Test: `users/tests/test_password_reset.py`

**Interfaces:**
- Produces: `POST /api/auth/password-reset/` → `202` always (never reveals whether the
  email exists). `POST /api/auth/password-reset/confirm/` → `200 {}` or `400 {detail}`.
  Reset token format: `"{uidb64}.{token}"` — a period separator, chosen deliberately
  because Django's own token format (`default_token_generator.make_token`) already
  contains a literal `-` internally, so naively joining/splitting on `-` would corrupt a
  token whose uid or hash also happens to contain one. Neither `urlsafe_base64_encode`'s
  alphabet nor Django's token format contains `.`, making it a safe, unambiguous separator.

- [ ] **Step 1: Write the failing tests**

```python
# users/tests/test_password_reset.py
import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.tokens import default_token_generator
from django.core import mail
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode

User = get_user_model()


@pytest.mark.django_db
def test_password_reset_request_always_returns_202(api_client):
    response = api_client.post("/api/auth/password-reset/", {"email": "nobody@flux.app"})
    assert response.status_code == 202
    assert len(mail.outbox) == 0


@pytest.mark.django_db
def test_password_reset_request_sends_email_for_a_real_user(api_client):
    User.objects.create_user(email="demo@flux.app", password="oldpassword123")
    response = api_client.post("/api/auth/password-reset/", {"email": "demo@flux.app"})
    assert response.status_code == 202
    assert len(mail.outbox) == 1
    assert "demo@flux.app" in mail.outbox[0].to


@pytest.mark.django_db
def test_confirm_with_valid_token_resets_the_password(api_client):
    user = User.objects.create_user(email="reset@flux.app", password="oldpassword123")
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    token = default_token_generator.make_token(user)
    response = api_client.post(
        "/api/auth/password-reset/confirm/",
        {"token": f"{uid}.{token}", "new_password": "newpassword456"},
    )
    assert response.status_code == 200
    user.refresh_from_db()
    assert user.check_password("newpassword456")


@pytest.mark.django_db
def test_confirm_with_an_invalid_token_fails(api_client):
    response = api_client.post(
        "/api/auth/password-reset/confirm/",
        {"token": "bogus.token", "new_password": "whatever123"},
    )
    assert response.status_code == 400
```

- [ ] **Step 2: Run test to verify it fails**

Run: `poetry run pytest users/tests/test_password_reset.py -v`
Expected: FAIL — `404` (no `/api/auth/password-reset/*` routes yet).

- [ ] **Step 3: Write the password reset views**

Add to `users/views.py` (append):

```python
from django.contrib.auth.tokens import default_token_generator
from django.core.mail import send_mail
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode


class PasswordResetRequestView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        email = request.data.get("email")
        try:
            user = User.objects.get(email=email)
        except User.DoesNotExist:
            user = None

        if user is not None:
            uid = urlsafe_base64_encode(force_bytes(user.pk))
            token = default_token_generator.make_token(user)
            reset_link = f"http://localhost:5173/reset-password/{uid}.{token}"
            send_mail(
                subject="Reset your Flux password",
                message=f"Reset your password: {reset_link}",
                from_email=None,
                recipient_list=[email],
            )
        return Response(status=status.HTTP_202_ACCEPTED)


class PasswordResetConfirmView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        raw_token = request.data.get("token", "")
        new_password = request.data.get("new_password")
        try:
            uid, token = raw_token.split(".", 1)
            user_id = urlsafe_base64_decode(uid).decode()
            user = User.objects.get(pk=user_id)
        except (ValueError, TypeError, User.DoesNotExist):
            return Response({"detail": "Invalid or expired token"}, status=status.HTTP_400_BAD_REQUEST)

        if not default_token_generator.check_token(user, token):
            return Response({"detail": "Invalid or expired token"}, status=status.HTTP_400_BAD_REQUEST)

        user.set_password(new_password)
        user.save(update_fields=["password"])
        return Response({}, status=status.HTTP_200_OK)
```

- [ ] **Step 4: Wire the URLs**

```python
# users/urls.py
from django.urls import path

from .views import (
    CsrfView,
    GoogleAuthView,
    LoginView,
    LogoutView,
    MeView,
    PasswordResetConfirmView,
    PasswordResetRequestView,
    RegisterView,
)

urlpatterns = [
    path("csrf/", CsrfView.as_view(), name="csrf"),
    path("register/", RegisterView.as_view(), name="register"),
    path("login/", LoginView.as_view(), name="login"),
    path("me/", MeView.as_view(), name="me"),
    path("logout/", LogoutView.as_view(), name="logout"),
    path("google/", GoogleAuthView.as_view(), name="google"),
    path("password-reset/", PasswordResetRequestView.as_view(), name="password_reset"),
    path("password-reset/confirm/", PasswordResetConfirmView.as_view(), name="password_reset_confirm"),
]
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `poetry run pytest users/tests/test_password_reset.py -v`
Expected: `4 passed`

- [ ] **Step 6: Run the full suite**

Run: `poetry run pytest -v`
Expected: `23 passed`

- [ ] **Step 7: Commit**

```bash
git add users/views.py users/urls.py users/tests/test_password_reset.py
git commit -m "feat: add password-reset request and confirm endpoints"
```

---

## Task 9: Final verification and documentation

**Files:**
- Modify: `flux-backend/CLAUDE.md` (first commit of this file — it existed locally but was
  never `git add`ed)

**Interfaces:** None (verification-only task, no new code).

- [ ] **Step 1: Run the full automated suite with coverage**

Run: `poetry run pytest -v --cov=users`
Expected: `23 passed`, coverage report shown for `users/`.

- [ ] **Step 2: Run Django's system check**

Run: `poetry run python manage.py check`
Expected: `System check identified no issues (0 silenced).`

- [ ] **Step 3: Manual smoke test against a live dev server**

```bash
docker compose up -d
```

Wait for the `web` service to be ready, then:

```bash
curl -c /tmp/flux-cookies.txt -s -o /dev/null -w "%{http_code}\n" \
  -X POST http://localhost:8000/api/auth/register/ \
  -H "Content-Type: application/json" \
  -d '{"email":"smoke@example.com","password":"testpass123","first_name":"Smoke","last_name":"Test","date_of_birth":"1990-01-01","primary_currency":"USD"}'
```
Expected: `200`

```bash
curl -b /tmp/flux-cookies.txt -s http://localhost:8000/api/auth/me/
```
Expected: JSON body with `"email":"smoke@example.com"`.

```bash
curl -b /tmp/flux-cookies.txt -s -o /dev/null -w "%{http_code}\n" \
  -X POST http://localhost:8000/api/auth/logout/
```
Expected: `204`

```bash
curl -b /tmp/flux-cookies.txt -s -o /dev/null -w "%{http_code}\n" \
  http://localhost:8000/api/auth/me/
```
Expected: `401` (session cleared by logout)

```bash
rm /tmp/flux-cookies.txt
docker compose down
```

- [ ] **Step 4: Update and commit `CLAUDE.md`'s Current Status**

Update the `## Current status` section of `flux-backend/CLAUDE.md` to read:

```markdown
## Current status

_Keep this section current as milestones land._

- Auth rewritten from JWT-bearer to httpOnly-cookie sessions
  (`feature/auth-session-migration`), matching flux-frontend's `useAuth` contract exactly.
  Hybrid auth: Django sessions for the web endpoints below, existing `simplejwt`
  `token/`/`token/refresh/` endpoints kept unchanged for a future mobile client.
- Custom `User` model (email-only login, `date_of_birth`, `primary_currency`) plus a
  separate `UserProfile` (`country`, `phone_number`, `timezone`, `avatar_url` — all
  nullable, filled in later via a Settings page that doesn't exist on the frontend yet).
- Full `/api/auth/` endpoint surface implemented: `csrf/`, `register/`, `login/`, `me/`
  (GET+PATCH), `logout/`, `google/`, `password-reset/`, `password-reset/confirm/`. No
  `/v1/` prefix — matches flux-frontend's `apiClient` exactly.
- `pytest-django` test infrastructure in place; 23 tests covering every endpoint's
  success and failure paths.
- Password reset uses Django's console email backend — no real SMTP provider or Celery
  yet.
- No Plaid integration, transaction-categorization service, bills app, or splitting app
  yet — see "Domain apps still needed" above.
- Country collection is deferred to a future Settings page (not yet built on the
  frontend); the `accounts` (Plaid) app will need to handle a `null` country gracefully
  when it's built.
```

Then commit (this is also the first time `CLAUDE.md` itself is tracked in git):

```bash
git add CLAUDE.md
git commit -m "docs: update CLAUDE.md current status for auth session migration"
```

- [ ] **Step 5: Push and open a PR**

```bash
git push -u origin feature/auth-session-migration
```

Then open a PR to `main` titled `[Backend] Migrate auth to httpOnly-cookie sessions,
add User/UserProfile split` (per this repo's git workflow — do not merge it yourself).

---

## Post-plan notes

- **Frontend follow-up (separate, not part of this plan):** `flux-frontend`'s `apiClient`
  needs a request interceptor reading the `csrftoken` cookie and attaching it as
  `X-CSRFToken` on state-changing requests, and should call `GET /api/auth/csrf/` once on
  app boot to guarantee the cookie exists. Session-cookie auth needs CSRF protection that
  the old bearer-token flow didn't.
- **Settings page (future):** when `flux-frontend` builds its Settings page (last in
  CLAUDE.md's page-priority order), it can start sending `country`/`phone_number`/
  `timezone`/`avatar_url` through the already-built `PATCH /api/auth/me/` endpoint — no
  backend changes needed.
- **`accounts` (Plaid) app (future, separate plan):** must handle `UserProfile.country`
  being `null` gracefully, since a user can reach bank-linking before ever visiting
  Settings.
- **Celery / real email (future, separate plan):** swap `EMAIL_BACKEND` for a real
  provider and move `send_mail` calls onto a Celery task once one is picked.
