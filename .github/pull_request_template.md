## Summary

<!-- Describe what this PR changes (frontend / backend / both) and which phase it belongs to (Phase 1 / 2 / 3) -->

## Multi-Tenancy & Security Checklist (Required)

- [ ] Every Django queryset/endpoint is scoped to a server-verified `venue_id` (`.for_venue(venue_id)` + `tenant_db_context(venue_id)`).
- [ ] New or modified tenant tables have `ENABLE ROW LEVEL SECURITY` + `FORCE ROW LEVEL SECURITY` via Django `RunSQL` migrations.
- [ ] Cross-tenant `pytest-django` isolation test added/updated (proving Venue A cannot access Venue B data at both API and RLS levels).
- [ ] Inputs validated with Pydantic/DRF/Zod; prices, totals, and roles verified server-side.
- [ ] No secrets (`DJANGO_SECRET_KEY`, `SUPABASE_SERVICE_ROLE_KEY`) or sensitive fields exposed to client code.

## RTL, Mobile & Performance Checklist

- [ ] Tested in Arabic (`dir="rtl"`) and LTR (`fr`/`en`) using logical Tailwind properties (`ms-*`/`me-*`/`ps-*`/`pe-*`).
- [ ] Verified on a `360x800` mobile viewport (no horizontal overflow, WebP thumbnails used in lists).
- [ ] Django migrations generated cleanly (`python manage.py makemigrations --check --dry-run` passes).
