---
name: dev-workflow-rtl-perf
description: >-
  Use this skill for day-to-day feature development in ScanQR: Next.js App
  Router structure, Arabic RTL styling rules, translation helpers, slow-phone
  performance optimization, and Git/PR workflow.
---

# Dev Workflow, Arabic RTL & Slow-Phone Performance Skill

## 1. Recommended Monorepo Folder Structure

```text
scanqr/
├── frontend/                     # Next.js (App Router) -> deployed to Vercel
│   ├── src/
│   │   ├── app/
│   │   │   ├── (marketing)/      # apex domain: yourdomain.com
│   │   │   ├── t/[code]/route.ts # QR/NFC smart link -> calls Django scan API -> 302 redirect
│   │   │   ├── site/[slug]/      # rewritten from [slug].yourdomain.com (SSR/ISR)
│   │   │   └── dashboard/        # rewritten from app.yourdomain.com (Owner/Staff UI)
│   │   ├── lib/
│   │   │   ├── api.ts            # typed client to Django API (OpenAPI generated types)
│   │   │   ├── tenant.ts         # host parsing & reserved slugs
│   │   │   └── i18n.ts           # RTL detection + translation fallback helper
│   │   └── middleware.ts         # subdomain routing & security headers
│   └── package.json
├── backend/                      # Django 5.x API -> deployed to Railway/Render/Fly.io
│   ├── config/                   # settings, urls, wsgi/asgi, celery
│   ├── apps/                     # core, media_assets, menu, site_builder, tracking, loyalty, orders, billing
│   ├── tests/                    # pytest-django + test_tenant_isolation.py
│   ├── manage.py
│   └── pyproject.toml
└── docker-compose.yml            # local Postgres + Redis for development & RLS tests
```

## 2. Arabic RTL Rules (Zero-Bug Approach)

1. Set `<html lang={lang} dir={lang === 'ar' ? 'rtl' : 'ltr'}>` in the root/site layout.
2. **Never use physical directional classes** in Tailwind:
   - Use `ms-4` / `me-4` instead of `ml-4` / `mr-4`.
   - Use `ps-4` / `pe-4` instead of `pl-4` / `pr-4`.
   - Use `start-0` / `end-0` instead of `left-0` / `right-0`.
   - Use `text-start` / `text-end` instead of `text-left` / `text-right`.
   - Use `rounded-s-lg` / `rounded-e-lg` instead of `rounded-l-lg` / `rounded-r-lg`.
3. Flip directional icons (arrows, chevrons) with `rtl:rotate-180`.
4. Keep phone numbers (`phone_e164`), prices, and URLs readable in RTL using `dir="ltr"` + `inline-block` where needed.
5. Load a crisp Arabic webfont (e.g., `Cairo` or `IBM Plex Sans Arabic`) via `next/font/google` with `display: 'swap'` to prevent layout shift.

## 3. Slow-Phone Performance Rules

Cafés often have weak indoor 3G/4G and guests scan QR codes on budget Android devices:
- **Server Components by default**: Keep public menu rendering on the server; ship minimal client JS (only interactive filters, language switch, item modal, cart).
- **Images**: Always convert uploads to WebP/AVIF, generate a small `thumb_key` (~300px wide, <35KB) for menu cards, set explicit `width`/`height` to prevent CLS, and `priority` only on the hero image.
- **Animations**: Check `venue.animations_enabled` AND CSS `motion-safe:` — disable heavy transitions when false.
- **Caching**: Cache public venue menu reads using Next.js `revalidateTag(\`venue:\${venueId}:menu\`)` and invalidate immediately when the owner saves a menu edit.

## 4. Git & Feature Branch Workflow

1. Branch from `main`: `feat/phase1-menu-editor`, `fix/rtl-header-overflow`, `sec/rls-order-items`.
2. Keep PRs small and focused on one vertical slice.
3. Before pushing, run locally:
   `pnpm typecheck && pnpm lint && pnpm test:unit && pnpm test:db`
4. Open a PR against `main` -> GitHub Actions CI + Vercel Preview Deployment run automatically -> verify preview on a mobile viewport in both Arabic (`ar`) and French/English (`fr`/`en`) before merging.
