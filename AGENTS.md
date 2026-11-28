# ScanQR — Project Rules & Multi-Tenant Architecture Contract

This repository is a **multi-tenant SaaS platform for cafés and restaurants** (QR/NFC smart menus, one-page venue sites, customer loyalty stamps, item ratings, WhatsApp engagement, table ordering, and cash-only subscription billing).

Reference specs:
- Schema blueprint: `schema.txt`
- Scope & phased roadmap: `projectdescription.txt`

---

## 1. Tech Stack Contract (Monorepo)

- **Frontend (`frontend/`)**: Next.js (App Router) + TypeScript (strict mode) + Tailwind CSS + `pnpm`, deployed on **Vercel**
- **Backend API (`backend/`)**: Django 5.x (Python 3.12+, Django Ninja or DRF) + **Django ORM** (single owner of database schema & migrations), deployed on **Railway / Render / Fly.io**
- **Database & Storage**: Supabase (PostgreSQL + Row Level Security + Supabase Storage via S3-compatible endpoint)
- **Background Jobs & Rate Limiting**: Redis (Upstash) + Celery / `django-q2` (WhatsApp reminders, weekly reports) + `django-ratelimit`
- **Multi-Tenant Routing**: Subdomain-based (`[slug].yourdomain.com`) on Vercel + `app.yourdomain.com` for owner/staff dashboard + apex domain (`yourdomain.com`) for marketing and short QR/NFC tag redirects (`/t/[code]`)
- **CI/CD**: GitHub Actions (Frontend + Backend + real PostgreSQL RLS isolation tests) + Vercel Preview/Production

---

## 2. Non-Negotiable Multi-Tenancy Rules (CRITICAL)

Every agent and developer MUST enforce these invariants on every PR, query, endpoint, and Django migration:

1. **Tenant Key Everywhere**:
   - The tenant identifier is `venue_id` (`uuid`, referencing `venues.id`).
   - Every tenant-owned Django model inherits from `TenantModel` and is queried via `.for_venue(venue_id)`. Never use unscoped `Model.objects.all()` or `get_object_or_404(Item, pk=id)` on tenant data.
   - For child tables in `schema.txt` that do not directly list `venue_id` (`category_translations`, `item_translations`, `item_media`, `item_variants`, `item_variant_translations`, `site_section_translations`, `section_media`, `order_items`), add a denormalized `venue_id` FK (strongly preferred on `order_items` and `item_variants`) or enforce tenant ownership via RLS `EXISTS` checks against the parent table.
2. **Never Trust Client-Supplied `venue_id`**:
   - **Public routes (`[slug].yourdomain.com`)**: Next.js resolves `slug` from the `Host` header and calls Django public endpoints (`/api/public/venues/{slug}/...`). Django verifies `Venue(slug=slug, status='active')`.
   - **Owner/Staff APIs**: Derive and verify `venue_id` exclusively from the authenticated user's `VenueMember` record (`user_id` + `venue_id` + `role`).
   - **Platform Admin**: Restricted to `users.is_platform_admin === true` (Django Admin + 2FA via `django-otp`), with audit logs for cross-tenant actions.
3. **Defense in Depth (Django ORM + PostgreSQL RLS)**:
   - Enable `ALTER TABLE ... ENABLE ROW LEVEL SECURITY;` and `FORCE ROW LEVEL SECURITY` via Django `migrations.RunSQL` on every tenant-owned table.
   - Django runtime MUST connect using a least-privilege `app_user` role (`NOBYPASSRLS`) and execute tenant queries inside `tenant_db_context(venue_id)` (`SELECT set_config('app.current_venue_id', %s, true)` inside `transaction.atomic()`).
4. **Storage Isolation**:
   - Store all `media` objects under `venues/{venue_id}/...` in Supabase Storage. Never allow a user of Venue A to read, overwrite, or delete storage keys belonging to Venue B.
5. **Cross-Tenant Test Mandate**:
   - Every new feature touching tenant data MUST include an automated `pytest-django` integration test proving Venue A cannot read, update, or delete Venue B's records (at both API and raw-SQL RLS layers).

---

## 3. Security & Integrity Rules

- **Server-Side Pricing**: Never trust `unit_price` or `total` sent from the client when creating `orders` / `order_items`. Always read authoritative prices from `items` / `item_variants` inside `transaction.atomic()` in Django.
- **Loyalty Fraud Prevention**: `visits` start as `pending` and can only transition to `confirmed` by an authenticated `VenueMember` (`owner` or `staff`) belonging to that `venue_id`.
- **Rate Limiting**: Protect customer phone OTP login, `/t/[code]` scan recording, ratings, and order creation with Redis-backed rate limiting.
- **Input Validation**: Validate all Django API payloads with Pydantic (Django Ninja) or DRF Serializers, and Next.js form inputs with Zod.
- **No Secrets in Code**: Never commit `.env*` files, `DJANGO_SECRET_KEY`, `SUPABASE_SERVICE_ROLE_KEY`, or webhook secrets.

---

## 4. Arabic RTL, i18n & Slow-Phone Performance

- **RTL First-Class**: Support Arabic (`ar`, `dir="rtl"`) alongside LTR languages (`fr`, `en`). Always use Tailwind logical properties (`ms-*`, `me-*`, `ps-*`, `pe-*`, `start-*`, `end-*`, `text-start`, `text-end`) instead of `ml-*`/`mr-*`/`left-*`/`right-*`.
- **Translation Fallbacks**: Always fall back from requested `lang` to `venues.default_lang`, then any available translation.
- **Slow-Phone Budget**: Target low-end Android phones on 3G/4G:
  - Render public menus as Next.js Server Components with ISR/tag caching (`revalidateTag`) backed by fast Django read endpoints.
  - Generate WebP thumbnails (`media.thumb_key`) on upload in Django (`Pillow`); serve thumbnails in lists and lazy-load full images.
  - Respect `venues.animations_enabled` and `prefers-reduced-motion`.

---

## 5. Phased Delivery Discipline

Follow the 3-stage release plan in `projectdescription.txt`:
- **Phase 1 (MVP)**: Auth, Arabic RTL, Menu editor, One-page site, QR/NFC tags + scan tracking, Owner dashboard.
- **Phase 2 (Growth)**: Customer phone login, Loyalty stamps + staff screen, Ratings/reviews, WhatsApp reminders & weekly report.
- **Phase 3 (Pro)**: Table ordering + kitchen screen, Staff roles, Cash billing (`subscriptions`, `invoices`, `payments`), Platform admin hardening.

Do not build Phase 3 features prematurely during Phase 1 unless explicitly requested.

---

## 6. Available Project Skills

Before working in these areas, load the corresponding skill in `.agents/skills/`:
- `django-multitenant-backend`: Django (Ninja/DRF) models, migrations, `TenantManager`, RLS context, `pytest-django`, Celery, `bandit`/`pip-audit`, and hosting.
- `multitenant-architecture`: Subdomain routing on Vercel, Next.js <-> Django trust boundary, reserved slugs, and `schema.txt` multi-tenant audit.
- `database-supabase-rls`: Supabase PostgreSQL connection pooling, `app_user` (`NOBYPASSRLS`) role, RLS SQL templates, Supabase Storage, and IDE DB tools.
- `cybersecurity-audit`: Threat model, OWASP + multi-tenant security checklist, auth, abuse prevention, CORS, and headers.
- `testing-strategy`: `pytest-django` cross-tenant DB/RLS tests, Vitest frontend unit tests, Playwright Arabic RTL & slow-phone E2E.
- `dev-workflow-rtl-perf`: Next.js (`frontend/`) + Django (`backend/`) monorepo conventions, Arabic RTL rules, slow-phone performance, and PR workflow.
- `hospitality-ux-simplicity`: Mandatory UI/UX design standard for non-technical café/restaurant owners — zero jargon, no unnecessary filters/tables, 1-click shortcuts, rich icons, human timelines, and 3-second clarity.
