# Auth Session Migration & Profile Model — Design

**Status:** Approved, ready for implementation planning.
**Repo:** flux-backend
**Related:** flux-frontend's `useAuth`/`apiClient` (built in `feature/design-system-and-dashboard`,
merged via PR #2) already implements the client side of this contract against MSW mocks
(`src/mocks/handlers.ts`) — this spec makes the real backend match it.

## Problem

`flux-backend` currently authenticates via `djangorestframework-simplejwt`: tokens are
returned in the JSON response body and sent back via an `Authorization: Bearer` header.
`flux-frontend`'s `useAuth`/`apiClient` — already built, tested, and merged — expects
httpOnly-cookie session auth instead: `apiClient` sends `withCredentials: true` and every
auth endpoint is expected to return `{user}` JSON with the session held in a cookie, never
a token in the body. These are incompatible; the backend must move to match the frontend,
which is the harder-to-change side (already shipped).

Additionally: the current backend only implements `POST /register/` (returning
`{"message": ...}`, not a user), on Django's default `User` model, under a `/api/v1/auth/`
prefix. Everything else (login, logout, me, google, password-reset) doesn't exist yet.
The frontend's registration wizard collects `date_of_birth` and `primary_currency`, but the
default `User` model has neither.

## Architecture

**Hybrid auth.** Web auth endpoints (`login`, `register`, `google`, `me`, `logout`) use
Django's built-in session framework — an httpOnly `sessionid` cookie, server-side session
store. The existing `simplejwt` `token/` / `token/refresh/` endpoints are left untouched,
reserved for a future mobile client (which can't use cookies as naturally as a browser).
`REST_FRAMEWORK['DEFAULT_AUTHENTICATION_CLASSES']` becomes
`[SessionAuthentication, JWTAuthentication]` — DRF tries each in order, first match wins,
so the two mechanisms coexist without interfering. There is exactly one `User` per person
regardless of which client (web session or future mobile JWT) they authenticate from — no
per-client duplication of identity or data.

**URL prefix.** Drops from `/api/v1/auth/` to `/api/auth/`, matching the frontend's
`apiClient` (`baseURL: '/api'`) and its MSW mock paths exactly. No version prefix — revisit
if/when a real second API version is needed.

## Data model

Two models, split by "signup-critical" vs. "settings-page, fill-in-later":

```python
# users/models.py
class User(AbstractUser):
    email = models.EmailField(unique=True)
    date_of_birth = models.DateField(null=True, blank=True)
    primary_currency = models.CharField(
        max_length=3, choices=[('USD', 'USD'), ('CAD', 'CAD')], default='USD'
    )

class UserProfile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='profile')
    country = models.CharField(max_length=2, null=True, blank=True)  # ISO 3166-1 alpha-2, e.g. 'US'/'CA'
    phone_number = models.CharField(max_length=20, null=True, blank=True)
    timezone = models.CharField(max_length=64, null=True, blank=True)  # IANA tz name, e.g. 'America/Toronto'
    avatar_url = models.URLField(null=True, blank=True)
```

- `User` holds what registration actually collects today (`date_of_birth`,
  `primary_currency`) plus the identity fields `AbstractUser` already provides
  (`email`, `first_name`, `last_name`, password hashing). `email` gets `unique=True` since
  login is by email, not username.
- `UserProfile` holds everything that's optional and edited later via the (not-yet-built)
  Settings page: `country`, `phone_number`, `timezone`, `avatar_url`. All nullable. This
  model is deliberately the place future settings/profile fields accumulate — adding a
  field here never requires touching the core auth model or its migrations.
- A `UserProfile` row is created automatically (`post_save` signal or `get_or_create` in
  the serializer) whenever a `User` is created, so `request.user.profile` is always safe
  to access without a `None` check.
- `AUTH_USER_MODEL = 'users.User'`. Introduced now, while the project is pre-launch with
  no real data — swapping the user model after real migrations exist against the default
  `auth.User` is a much harder operation. Local dev Postgres will be dropped and recreated;
  `budgeting`'s existing migration already references `settings.AUTH_USER_MODEL` (not a
  hardcoded `auth.User` FK), so it regenerates cleanly against the new model with no data
  migration needed.

## Endpoints

All under `/api/auth/`. `GET`/`PATCH /me/` return the profile nested under the user:

```json
{
  "user": {
    "id": 1,
    "email": "demo@flux.app",
    "first_name": "Demo",
    "last_name": "User",
    "date_of_birth": "1994-04-17",
    "primary_currency": "USD",
    "profile": {
      "country": null,
      "phone_number": null,
      "timezone": null,
      "avatar_url": null
    }
  }
}
```

| Method/Path | Body in | Success | Failure |
|---|---|---|---|
| `POST /login/` | `{email, password}` | `200 {user}`, sets session cookie | `400 {detail}` invalid credentials |
| `POST /register/` | `{email, password, first_name, last_name, date_of_birth, primary_currency}` | `200 {user}`, sets session cookie | `400 {detail}` (e.g. duplicate email) |
| `GET /me/` | – | `200 {user}` | `401` no session |
| `PATCH /me/` | any subset of core (`date_of_birth`, `primary_currency`) and/or `profile` (`country`, `phone_number`, `timezone`, `avatar_url`) fields | `200 {user}` | `401` no session |
| `POST /logout/` | – | `204` | – |
| `POST /google/` | `{id_token}` | `200 {user, is_new_user}` | `400`/`401` invalid Google token |
| `POST /password-reset/` | `{email}` | `202` always (anti-enumeration) | – |
| `POST /password-reset/confirm/` | `{token, new_password}` | `200 {}` | `400 {detail}` invalid/expired token |

**Google sign-in.** ID token verified server-side via the `google-auth` library
(`google.oauth2.id_token.verify_oauth2_token`). A verified token yields `email`,
`email_verified`, `given_name`, `family_name`, `name`, `picture`, `locale` — nothing
Flux-specific (no birthdate, currency, or country; Google has no concept of these). On a
new account, `first_name`/`last_name` are seeded from `given_name`/`family_name` and
`avatar_url` from `picture`; `date_of_birth` stays `null`. `is_new_user` in the response is
derived the same way the frontend already derives `needsOnboarding` (Task 9's fix):
whether `date_of_birth` is still `null` after find-or-create, so both sides agree on what
"needs onboarding" means without duplicating the definition.

**Country collection.** Deferred to the Settings page (not yet built on the frontend) —
the registration wizard stays exactly as already shipped (4 steps, no frontend change).
`UserProfile.country` simply sits `null` until a user fills it in later. Note: a user can
reach the "connect a bank" step before the backend knows their country, so the `accounts`
(Plaid) app — a separate, later effort — will need to handle a `null` country gracefully
(e.g. prompt for it at that point, or default-scope to a broader institution list) when
it's built.

## CORS / CSRF

- `CORS_ALLOWED_ORIGINS` updated to `http://localhost:5173` (Vite's actual dev port; the
  current config has a stale `:3000`).
- `CORS_ALLOW_CREDENTIALS = True`.
- `SESSION_COOKIE_SAMESITE = 'Lax'` (adequate for local dev; revisit for cross-subdomain
  production later).
- Frontend follow-up (tracked separately, not part of this backend plan): `apiClient` needs
  an interceptor reading the `csrftoken` cookie and attaching `X-CSRFToken` on
  state-changing requests, since session-cookie auth needs CSRF protection that bearer-token
  auth didn't.

## Password reset

`EMAIL_BACKEND = 'django.core.mail.backends.console.EmailBackend'` — the reset link is
logged to the dev server console, no real SMTP provider or async delivery yet. Token
generation uses Django's built-in `PasswordResetTokenGenerator`. `password-reset/` always
returns `202` regardless of whether the email exists, matching the frontend's already-built
anti-enumeration behavior.

## Testing

`pytest-django` + `pytest-cov` added as dev dependencies (Poetry), replacing the empty
`TestCase` stub files with real coverage of each endpoint above (success + failure paths),
plus the `User`/`UserProfile` model layer (auto-created profile, unique email constraint).

## Explicitly out of scope for this pass

- Celery / Redis / real email delivery — add when a real email provider is picked.
- `country` collection UI (Settings page doesn't exist on the frontend yet).
- Plaid (`accounts`), `transactions`, `bills`, `splitting` apps — separate, later efforts
  per `flux-backend/CLAUDE.md`'s "Domain apps still needed" list.
- Frontend CSRF-interceptor change — a small, separate `flux-frontend` follow-up.
