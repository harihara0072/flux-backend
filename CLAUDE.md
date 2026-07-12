# Flux — Backend

Flux is a personal finance app: bank-linked transaction tracking with
AI-assisted categorization (user-editable), budgets, recurring bills, and
Splitwise-style expense splitting with friends/groups. US + Canada at launch,
more countries later. This is the Django API shared by the web client
(`flux-frontend` repo) and a future mobile client.

## Tech stack

Django 4.2 · Django REST Framework · djangorestframework-simplejwt (JWT auth,
15min access / 7day refresh, rotation + blacklist on) · PostgreSQL ·
django-cors-headers · python-decouple (env config) · Poetry · Docker Compose.

## Existing apps

- `users` — auth/profile
- `budgeting` — budget category tracking

Both are the reference pattern for new apps: `models.py`, `serializers.py`,
`views.py`, `urls.py`, `admin.py`, `tests.py`, registered in
`flux_core/settings.py` `INSTALLED_APPS` and included from `flux_core/urls.py`.

## Domain apps still needed

- **accounts** — Plaid Link integration: institution/account linking, access
  token storage (encrypted at rest — this is a credential, treat it like one),
  balance sync, webhook handling for transaction updates.
- **transactions** — the synced transaction ledger, plus the categorization
  service. Categorization should be a swappable service interface (a rules
  engine for common merchant/MCC matches, falling back to an LLM call for
  ambiguous cases) — the AI provider (Claude vs OpenAI vs hybrid) isn't
  decided yet, so don't hardcode a provider into the transaction model/flow;
  put it behind an interface. Users must be able to override any category.
- **bills** — recurring bill definitions + due-date tracking, feeds the
  frontend's "upcoming bills" and "due in 7 days" views.
- **splitting** — groups, group expenses, per-member balances, settle-up.
  This is the Splitwise-style feature; it's a distinct ledger from personal
  transactions (a group expense isn't necessarily tied to a linked bank
  transaction).

Bank aggregator: **Plaid** (covers both US and Canada, has Transactions/
Auth/Identity APIs — this is the assumed provider, not just an option).

## Multi-currency

Users can hold both USD and CAD accounts. Don't assume a single currency per
user — every `Account`/`Transaction` needs its own currency field, and any
aggregate figure (net worth, etc.) needs an explicit reporting-currency
conversion step rather than naive summation.

## Planned: weather-aware greeting endpoint

The frontend dashboard shows a witty time+weather-aware greeting (see
flux-frontend's `design/dashboard-mockup.html` — the time-of-day part is
already live client-side; weather is currently simulated). For the real
version: an endpoint that takes lat/lon (browser geolocation, or a fallback
saved location on the user's profile), calls a weather provider server-side
(Open-Meteo is free/keyless and enough for this — no need for a paid API),
and caches the result ~30 min per user. Never call the weather provider
directly from the frontend — keep it server-side even though Open-Meteo
doesn't require a secret key, so the caching and fallback logic live in one
place.

## Build order

Frontend is building against MSW-mocked responses shaped like this app's
future DRF serializer output (see flux-frontend CLAUDE.md). When implementing
each domain app here, check `flux-frontend/design/` and any mock fixtures
that have landed by then for the exact field names/shapes already agreed
with the frontend, so the two don't drift.

## Git workflow

- Never commit directly to `main`.
- Always work on a feature branch: `feature/<short-description>`.
- Always open a PR to `main` — never merge it yourself.
- PR title format: `[Backend] Short description of change`.
- One logical change per PR.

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
- `pytest-django` test infrastructure in place; full endpoint coverage including
  success/failure paths and the security hardening below.
- Password reset uses Django's console email backend — no real SMTP provider or Celery
  yet.
- Security hardening added beyond the original design (post-implementation review):
  `GoogleAuthView` now rejects deactivated (`is_active=False`) accounts and unverified
  Google emails; `login/`, `password-reset/`, and `google/` are rate-limited
  (`ScopedRateThrottle`); registration and password-reset-confirm now run the project's
  configured `AUTH_PASSWORD_VALIDATORS` (previously configured but never invoked);
  `SESSION_COOKIE_SECURE`/`CSRF_COOKIE_SECURE` are now `not DEBUG`.
- Fixed a backend CSRF bug: `CSRF_TRUSTED_ORIGINS` was unset, so Django rejected every
  authenticated POST/PATCH from the frontend dev origin (`http://localhost:5173`, a
  different port than the backend) with `403 CSRF Failed: Origin checking failed` — this
  fires on the Origin-header check, before the CSRF token itself is even compared, so it
  happened regardless of whether the frontend attached a valid `X-CSRFToken`. Now set to
  mirror `CORS_ALLOWED_ORIGINS`.
- Known follow-ups (not yet done): the `rest_framework_simplejwt.token_blacklist` app is
  not installed, so `BLACKLIST_AFTER_ROTATION=True` currently no-ops — a stolen JWT
  refresh token is not revoked on password reset (low current impact, since this
  branch's endpoints don't issue JWTs yet — reserved for a future mobile client). The
  password-reset email's link also hardcodes `http://localhost:5173` rather than reading
  from settings/env.
- **Required frontend follow-up (separate repo, not done here):** flux-frontend's
  `apiClient` needs a request interceptor that reads the `csrftoken` cookie and attaches
  it as `X-CSRFToken` on state-changing requests, plus a call to `GET /api/auth/csrf/`
  once on app boot to seed that cookie. Without it, session-cookie auth's CSRF
  protection will reject every POST/PATCH from the browser.
- No Plaid integration, transaction-categorization service, bills app, or splitting app
  yet — see "Domain apps still needed" above.
- Country collection is deferred to a future Settings page (not yet built on the
  frontend); the `accounts` (Plaid) app will need to handle a `null` country gracefully
  when it's built.
