---
name: django-multitenant-backend
description: >-
  Use this skill when building, migrating, testing, or securing the ScanQR
  backend with Django (Django REST Framework or Django Ninja) connected to
  Supabase PostgreSQL, including multi-tenant isolation, RLS, pytest-django,
  and Next.js (Vercel) integration.
---

# Django Multi-Tenant Backend Skill (ScanQR)

Use this skill if **Django** is the backend API (paired with a Next.js frontend on Vercel) and **Django ORM** is the single owner of PostgreSQL migrations in Supabase.

> **Golden Rule**: Never run both Drizzle and Django migrations against the same database. If Django owns the backend, Django ORM + `manage.py migrate` is the single source of truth for `schema.txt`.

---

## 1. Recommended Django Architecture & Packages

- **Core**: Django 5.x + Python 3.12+ + `uv` (or `poetry`) for fast reproducible lockfiles.
- **API Layer**: **Django Ninja** (FastAPI-style typed Pydantic schemas + OpenAPI docs) or **Django REST Framework (DRF)** + `drf-spectacular`.
- **Database**: `psycopg[binary]` + `dj-database-url` connected to Supabase PostgreSQL (`CONN_MAX_AGE = 0` when using Supabase Transaction Pooler port `6543`, or direct `5432` for migrations).
- **Storage**: `django-storages[s3]` pointed at Supabase Storage's S3-compatible endpoint (`venues/{venue_id}/{media_id}/...`) + `Pillow` for server-side WebP conversion & `thumb_key` generation.
- **Background Jobs (Phase 2 WhatsApp & Weekly Reports)**: `Celery` + Upstash Redis (or `django-q2` / `dramatiq`).
- **Rate Limiting**: `django-ratelimit` (backed by Redis) on OTP login, `/t/[code]` scan recording, ratings, and order creation.
- **Hosting**: Deploy Django on **Railway**, **Render**, **Fly.io**, or a VPS (with Gunicorn/Uvicorn), while Next.js stays on **Vercel** and calls Django over HTTPS.

### Recommended Django App Layout
```text
backend/
├── config/                  # settings (base/dev/prod), urls, wsgi/asgi, celery
├── apps/
│   ├── core/                # Plan, SiteTheme, Venue, User, VenueMember, tenant middleware & RLS utils
│   ├── media_assets/        # Media model, WebP/thumbnail pipeline, Supabase S3 storage
│   ├── menu/                # Menu, Category, Item, ItemVariant + *_translations
│   ├── site_builder/        # SiteSection, VenueLink, VenueLocation, OpeningHour
│   ├── tracking/            # Tag, Scan, EngagementEvent
│   ├── loyalty/             # Customer, LoyaltyProgram, Visit, Reward, ItemRating
│   ├── orders/              # Order, OrderItem (server-side pricing!)
│   └── billing/             # Subscription, Invoice, Payment (cash-only + Django Admin!)
└── tests/
    └── test_tenant_isolation.py
```

---

## 2. Multi-Tenancy & PostgreSQL RLS in Django (CRITICAL)

### A. App-Level Tenant Scoping
Create a base `TenantModel` and `TenantQuerySet` in `apps/core/models.py`:
- Every tenant-owned model inherits from `TenantModel` with `venue = models.ForeignKey("core.Venue", on_delete=models.CASCADE, db_index=True)`.
- Provide a `.for_venue(venue_id)` queryset method and **never** use unscoped `Model.objects.all()` or `get_object_or_404(Item, pk=id)` without filtering by verified `venue_id`.
- For child tables (`OrderItem`, `ItemVariant`, `*_translations`), either include `venue = ForeignKey(Venue, ...)` directly or enforce composite/parent RLS policies.

### B. Database-Level RLS Context Helper
Run every tenant-scoped view/service inside a transaction that sets `app.current_venue_id`:

```python
from contextlib import contextmanager
from django.db import connection, transaction

@contextmanager
def tenant_db_context(venue_id: str):
    with transaction.atomic():
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT set_config('app.current_venue_id', %s, true)",
                [str(venue_id)],
            )
        yield
```

- Connect Django runtime to Supabase using a non-`BYPASSRLS` role (`app_user`).
- Use the migration role (`DIRECT_URL`) ONLY for `python manage.py migrate`.
- Add PostgreSQL RLS policies via custom `migrations.RunSQL(...)` migrations so RLS is version-controlled alongside Django models.

### C. Next.js (Vercel) <-> Django Tenant Trust Boundary
- **Public café APIs**: Next.js resolves `[slug].yourdomain.com` -> passes `slug` (or calls `/api/public/venues/{slug}/menu/`). Django verifies `Venue.objects.get(slug=slug, status="active")`.
- **Owner/Staff APIs**: Authenticate with JWT / session cookie; Django ALWAYS derives `venue_id` from `VenueMember.objects.filter(user=request.user, venue_id=venue_id, role__in=allowed_roles)` — never trust client `venue_id` alone.
- **Platform Admin**: Leverage **Django Admin** (restricted to `is_platform_admin=True` + 2FA via `django-otp`) for venue onboarding, plans, and cash billing (`subscriptions`, `invoices`, `payments`).

---

## 3. Django Security & Quality Tooling

- **Linter & Formatter**: `ruff check .` and `ruff format --check .`
- **Type Checking**: `mypy .` with `django-stubs`
- **Security Scanners**:
  - `python manage.py check --deploy` (verify `SECURE_SSL_REDIRECT`, `SESSION_COOKIE_SECURE`, `CSRF_COOKIE_SECURE`, `SECURE_HSTS_SECONDS`, `ALLOWED_HOSTS`, `DEBUG=False`)
  - `bandit -r apps config` (Python static security analysis)
  - `pip-audit` (CVE scanning for Python dependencies)
- **CORS**: Use `django-cors-headers` with `CORS_ALLOWED_ORIGIN_REGEXES = [r"^https://([a-z0-9-]+\.)?yourdomain\.com$"]` (never `CORS_ALLOW_ALL_ORIGINS = True` with credentials).
- **Server-Side Integrity**:
  - Compute `OrderItem.unit_price` and `Order.total` inside `transaction.atomic()` from DB `Item`/`ItemVariant` prices.
  - Lock loyalty `Visit` confirmation & `Reward` redemption to verified `VenueMember` (`owner` or `staff`).

---

## 4. Testing Strategy (`pytest-django`)

Use `pytest`, `pytest-django`, and `factory-boy`:

1. **Mandatory Cross-Tenant Isolation Suite (`tests/test_tenant_isolation.py`)**:
   - Seed `venue_a` + `owner_a` + `item_a` and `venue_b` + `owner_b` + `item_b`.
   - Assert `owner_a` gets `404`/`403` when requesting `GET/PATCH/DELETE /api/venues/{venue_b.id}/items/{item_b.id}/` OR passing `item_b.id` under `venue_a`'s endpoint.
   - Assert raw SQL `SELECT count(*) FROM menu_item` inside `tenant_db_context(venue_a.id)` under `app_user` returns ONLY `venue_a`'s count (proving PostgreSQL RLS works).
2. **Standard Commands**:
   - `pytest -q` (unit + API + multi-tenant DB tests against PostgreSQL)
   - `ruff check . && mypy . && bandit -r apps config && pip-audit`
