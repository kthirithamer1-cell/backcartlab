---
name: multitenant-architecture
description: >-
  Use this skill whenever designing, implementing, or reviewing multi-tenant
  routing, subdomain resolution, tenant context propagation, Row Level Security
  (RLS) policies, or venue-scoped queries/mutations in ScanQR.
---

# Multi-Tenant Architecture Skill (ScanQR)

ScanQR uses **shared-database, shared-schema multi-tenancy** in PostgreSQL (Supabase) with **subdomain-based tenant routing** (`[slug].yourdomain.com`).

## 1. Subdomain Routing Architecture

| Host Pattern | Purpose | Tenant Context |
|---|---|---|
| `yourdomain.com` / `www.yourdomain.com` | Marketing landing, login, onboarding | None |
| `app.yourdomain.com` | Owner/Staff Dashboard & Platform Admin | Verified via session + `venue_members` |
| `yourdomain.com/t/[code]` | Short QR/NFC tag entry point | Resolves `tags.code` -> logs scan -> redirects to `[slug].yourdomain.com/#section` |
| `[slug].yourdomain.com` | Public café one-page site, menu, loyalty, ordering | Resolved from `venues.slug` where `status = 'active'` |

### Local Development Setup
- Use `*.localhost:3000` (e.g., `cafe-atlas.localhost:3000`, `app.localhost:3000`) — modern Chrome/Edge/Firefox resolve `*.localhost` to `127.0.0.1` automatically with zero `/etc/hosts` edits.
- Configure `NEXT_PUBLIC_ROOT_DOMAIN=localhost:3000` locally and `NEXT_PUBLIC_ROOT_DOMAIN=yourdomain.com` in Vercel Production.
- Handle Vercel Preview URLs (`*.vercel.app`) safely in `middleware.ts` so preview deployments don't break subdomain parsing.

### Reserved Subdomains (MUST Block on Venue Creation)
Never allow `venues.slug` to match:
`www`, `app`, `admin`, `api`, `auth`, `billing`, `cdn`, `docs`, `help`, `mail`, `media`, `static`, `status`, `support`, `t`, `qr`, `nfc`, `webhook`, `webhooks`.

Validate `venues.slug` with regex: `/^[a-z0-9](?:[a-z0-9-]{1,48}[a-z0-9])?$/`.

## 2. Tenant Context Propagation Pattern

1. **Middleware (`src/middleware.ts`)**:
   - Parse `Host` header (strip port, strip root domain).
   - Rewrite `[slug].yourdomain.com/path` -> `/site/[slug]/path` internally.
   - Rewrite `app.yourdomain.com/path` -> `/dashboard/path` internally.
   - Never expose `/site/[slug]` directly on the apex domain without canonical check.
2. **Server Helper (`src/lib/tenant.ts`)**:
   - `getPublicVenueBySlug(slug)`: Cached lookup returning `{ id, slug, defaultLang, timezone, themeCode, status, animationsEnabled }`. Returns `404` if missing or suspended.
   - `requireVenueMember(venueId, allowedRoles)`: Verifies authenticated `userId` exists in `venue_members` for `venueId` with `role IN allowedRoles`. Throws `403` otherwise.
   - `requirePlatformAdmin()`: Verifies `users.is_platform_admin === true`.
3. **Database Helper (`withTenantDb(venueId, fn)`)**:
   - Opens a Drizzle transaction.
   - Executes `SELECT set_config('app.current_venue_id', $1, true);` (transaction-local!).
   - Runs `fn(tx)` so PostgreSQL RLS enforces tenant isolation even if a developer forgets a `WHERE` clause.

## 3. Critical Schema Audit (From `schema.txt`)

Before creating Migration #1, apply these multi-tenant hardening fixes to `schema.txt`:

1. **Add `venue_id` (or composite FK) to child tables**:
   - `category_translations`, `item_translations`, `item_media`, `item_variants`, `item_variant_translations`, `site_section_translations`, `section_media`, `order_items`.
   - Adding `venue_id uuid NOT NULL REFERENCES venues(id) ON DELETE CASCADE` to `order_items` and `item_variants` makes RLS O(1) without subqueries.
2. **Scoped Uniqueness**:
   - `customers`: Add `UNIQUE (venue_id, phone_e164)` so the same phone number can be a customer at multiple cafés without colliding!
   - `item_ratings`: Decide whether `UNIQUE (venue_id, item_id, customer_id)` is desired so a customer updates their rating instead of spamming duplicates.
   - `opening_hours`: Add `CHECK (weekday BETWEEN 0 AND 6)` and index `(venue_id, weekday)`.
3. **Timestamps & Soft Safety**:
   - Add `created_at timestamptz NOT NULL DEFAULT now()` and `updated_at timestamptz NOT NULL DEFAULT now()` to core tables (`venues`, `users`, `items`, `orders`, `customers`, `subscriptions`, `invoices`, `payments`).
4. **High-Volume Indexes**:
   - `scans`: Index `(venue_id, scanned_at DESC)` and `(venue_id, tag_id, scanned_at DESC)`.
   - `engagement_events`: Index `(venue_id, kind, id DESC)`.
   - `orders`: Index `(venue_id, status, created_at DESC)` for the kitchen screen.

## 4. Verification Checklist

Before marking any multi-tenant feature done:
- [ ] `venue_id` is NEVER accepted blindly from `req.body` or `searchParams` without membership/host verification.
- [ ] Every Drizzle query uses `eq(table.venueId, venueId)` AND executes inside `withTenantDb(venueId, ...)`.
- [ ] RLS is enabled and forced on all new tables.
- [ ] Cross-tenant integration test exists and passes.
