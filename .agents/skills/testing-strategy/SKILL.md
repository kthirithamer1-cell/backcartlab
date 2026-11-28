---
name: testing-strategy
description: >-
  Use this skill when writing or running unit tests, multi-tenant database
  isolation tests, API/action tests, or Playwright E2E/RTL/mobile performance
  tests in ScanQR.
---

# Testing Strategy Skill (ScanQR)

## 1. Testing Pyramid

| Layer | Tool | Target | Runs In CI? |
|---|---|---|---|
| **Backend Static & Security** | `ruff` + `mypy` (`django-stubs`) + `bandit` + `pip-audit` | Python lint, types, static security, CVEs | Every PR |
| **Backend Unit & Multi-Tenant RLS Tests** | `pytest` + `pytest-django` + real PostgreSQL | Django models, serializers/schemas, API RBAC, and PostgreSQL RLS under non-`BYPASSRLS` `app_user` | Every PR |
| **Frontend Static & Unit Tests** | TypeScript (`tsc --noEmit`) + ESLint + Vitest | Next.js types, RTL logical-class rules, UI helpers, Zod schemas | Every PR |
| **E2E & Visual RTL Tests** | Playwright | Subdomain routing, Arabic RTL layout, QR `/t/[code]` redirect, owner menu CRUD, slow-3G phone simulation | PR to `main` / Nightly |

## 2. Mandatory Multi-Tenant Isolation Test Pattern

Every tenant-scoped repository or Server Action MUST have a test following this fixture pattern:

1. Seed **Venue A** (`slug: 'cafe-a'`) with Owner A, Staff A, Menu A, Item A, Customer A.
2. Seed **Venue B** (`slug: 'cafe-b'`) with Owner B, Staff B, Menu B, Item B, Customer B.
3. Assert all four isolation guarantees:
   - **Read isolation**: Calling list/get with Venue A context returns ZERO rows from Venue B (even when passing `itemB.id` directly).
   - **Write isolation**: Updating or deleting `itemB.id` with Venue A context fails / affects 0 rows.
   - **Role isolation**: Staff A cannot perform Owner A actions (e.g., edit venue theme, delete menu, view billing).
   - **RLS safety net**: Running a raw `SELECT * FROM items` (without a `WHERE` clause!) inside `withTenantDb(venueA.id, ...)` returns ONLY Venue A's items.

## 3. Domain-Specific Test Cases Required

- **i18n & RTL**:
  - Missing translation in requested language (`en`) falls back cleanly to `venues.default_lang` (`ar`).
  - Arabic pages render `<html lang="ar" dir="rtl">` with zero horizontal overflow on `360x800` viewport.
- **QR/NFC Smart Links**:
  - `/t/[valid-code]` inserts a `scans` row with correct `venue_id` and `tag_id` and returns `302` to `https://[slug].yourdomain.com/#[open_section]`.
  - `/t/[unknown-code]` returns `404` without leaking tenant info.
- **Loyalty & Ordering (Phases 2–3)**:
  - Customer cannot self-confirm a `visit`.
  - Submitting an `order` with a tampered client price ignores client price and persists DB `items.price` / `item_variants.price`.
  - Unavailable item (`is_available = false`) is rejected during order creation.

## 4. Slow-Phone & Mobile Verification (Playwright)

In Playwright E2E tests for public café pages:
- Test with mobile viewport (`360x800`, touch enabled).
- Verify public menu loads thumbnails (`thumb_key`) rather than unoptimized originals.
- Verify no console errors, no uncaught hydration mismatches, and Core Web Vitals stay within budget (LCP < 2.5s on Fast 3G emulation).

## 5. Commands Convention

Standardize commands across `frontend/` and `backend/` so CI and agents run the exact same checks:
- **Backend (`backend/`)**:
  - `ruff check . && ruff format --check .`
  - `mypy .`
  - `pytest -q` (includes `tests/test_tenant_isolation.py` against Postgres)
  - `bandit -r apps config && pip-audit`
- **Frontend (`frontend/`)**:
  - `pnpm typecheck` (`tsc --noEmit`)
  - `pnpm lint` (`eslint .`)
  - `pnpm test:unit` (`vitest run`)
  - `pnpm test:e2e` (`playwright test`)
