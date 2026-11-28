---
name: cybersecurity-audit
description: >-
  Use this skill when designing authentication, RBAC, API routes, Server Actions,
  media uploads, WhatsApp webhooks, payment/billing flows, or performing a
  security audit before merging a PR or releasing a phase.
---

# Cybersecurity & Multi-Tenant Hardening Skill (ScanQR)

## 1. Threat Model Priorities (Ordered by Risk)

1. **Cross-Tenant Data Leak (IDOR / Broken Access Control)**:
   - Attacker from Venue A guesses or replays a UUID from Venue B (`item_id`, `order_id`, `customer_id`, `invoice_id`, `media_id`).
   - **Control**: Every query filters by verified `venue_id` AND runs inside `withTenantDb(venueId, ...)` with PostgreSQL RLS (`FORCE ROW LEVEL SECURITY`) using a non-`BYPASSRLS` DB role.
2. **Price & Order Tampering**:
   - Client modifies JSON payload to set `unit_price: 0` or `total: 1`.
   - **Control**: Client submits only `{ itemId, variantId?, quantity }`. Server loads `items`/`item_variants` scoped to `venue_id`, checks `is_available = true`, snapshots `name_snapshot` and `unit_price`, and computes `total` inside a DB transaction.
3. **Loyalty Stamp Fraud**:
   - Customer replays visit requests to earn free rewards without being at the café.
   - **Control**: `visits` are created as `pending`; only an authenticated `owner` or `staff` member of that `venue_id` can confirm (`confirmed_by`) or redeem (`rewards.redeemed_by`). Rate-limit pending visit creation per `(venue_id, customer_id)`.
4. **OTP / SMS / WhatsApp Abuse (SMS Pumping)**:
   - Bots trigger thousands of phone login OTPs or WhatsApp messages.
   - **Control**: Strict sliding-window rate limits (Upstash Redis) per IP + per `phone_e164` + per `venue_id`, exponential cooldowns, E.164 normalization, and optional Turnstile/captcha on suspicious spikes.
5. **QR/NFC Scan & Analytics Flooding**:
   - Bot spams `/t/[code]` or `engagement_events` to inflate DB storage or corrupt owner stats.
   - **Control**: Rate-limit per IP + `visitor_id`, deduplicate rapid repeat scans within a short window (e.g., 60s), and keep `scans` writes lightweight/validated.
6. **Privilege Escalation (`staff` -> `owner` -> `platform_admin`)**:
   - **Control**: Explicit RBAC matrix checked server-side on every action:
     - `staff`: confirm visits, redeem rewards, view/update kitchen orders, toggle item availability.
     - `owner`: all `staff` permissions + menu/site editing, theme/settings, staff management, analytics, view invoices.
     - `platform_admin`: venue onboarding/suspension, plans, cash billing (`subscriptions`, `invoices`, `payments.received_by`). Never grant `is_platform_admin` via any public signup endpoint.
7. **Media Upload Attacks (XSS / Malware / Storage Exhaustion)**:
   - **Control**: Enforce max file size (e.g., 5MB images), validate magic bytes (not just file extension/MIME header), re-encode images to WebP server-side/via transform pipeline (strips EXIF GPS metadata & polyglot payloads), reject SVG uploads for untrusted users.
8. **Webhook Forgery (WhatsApp Cloud API)**:
   - **Control**: Verify `X-Hub-Signature-256` HMAC-SHA256 using timing-safe comparison (`crypto.timingSafeEqual`) on raw request body before processing any webhook payload.

## 2. Authentication & Session Standards

- **Owner/Staff/Admin Passwords**: Hash with `Argon2id` (or `scrypt` via Node `crypto` / Supabase Auth). Minimum 12 characters.
- **Sessions**: `HttpOnly`, `Secure`, `SameSite=Lax`, short-lived access + rotating refresh tokens, server-side revocation on logout/password reset/deactivation (`users.is_active = false`).
- **Subdomain Cookie Scope**: Keep dashboard auth cookies strictly scoped to `app.yourdomain.com` (never `.yourdomain.com`) so a vulnerability on a tenant site cannot steal owner/admin cookies.

## 3. HTTP Security Headers (`next.config.ts` / `vercel.json`)

Ensure every response sets:
- `Strict-Transport-Security: max-age=63072000; includeSubDomains; preload`
- `X-Content-Type-Options: nosniff`
- `X-Frame-Options: DENY`
- `Referrer-Policy: strict-origin-when-cross-origin`
- `Permissions-Policy: camera=(), microphone=(), geolocation=()`
- `Content-Security-Policy`: Restrict `script-src`, `img-src` (self + Supabase Storage CDN), `connect-src`, `frame-ancestors 'none'`.

## 4. Pre-Merge Security Audit Checklist

Run this checklist before merging any non-trivial PR:
- [ ] All inputs validated with Zod; no raw SQL string interpolation.
- [ ] Every Route Handler / Server Action verifies authentication, role, AND `venue_id` ownership.
- [ ] No `dangerouslySetInnerHTML` with unsanitized user content (especially `item_translations.description`, `site_section_translations.body`, `venue_links.url` — validate URLs start with `https://` or `http://`, never `javascript:`).
- [ ] No sensitive data (`password_hash`, `phone_e164`, internal tokens) leaked in RSC props, API JSON, or logs.
- [ ] `pnpm audit --audit-level=high` passes with no unaddressed critical/high vulnerabilities.
- [ ] Cash billing mutations (`invoices`, `payments`) are append-only/audited with `received_by` and never editable by venue owners.
