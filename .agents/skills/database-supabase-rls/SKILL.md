---
name: database-supabase-rls
description: >-
  Use this skill when configuring Supabase PostgreSQL connections for Django,
  writing PostgreSQL RLS policies via Django RunSQL migrations, configuring
  Supabase Storage buckets, or connecting the IDE to the database.
---

# Database Skill — Supabase PostgreSQL, RLS & Storage (Django-Owned)

## 1. Single Source of Truth

- **Django ORM** (`backend/apps/*/models.py` + `python manage.py makemigrations`) is the ONLY owner of database tables and migrations in Supabase PostgreSQL.
- Never run a second ORM migration tool against this database.

## 2. Connection Strings (Supabase + Django)

- `DATABASE_URL` (Runtime): Supabase **Transaction Pooler** (port `6543`) using a dedicated least-privilege PostgreSQL role `app_user` (`NOBYPASSRLS`). In Django `settings.py`, set `CONN_MAX_AGE = 0` and `DISABLE_SERVER_SIDE_CURSORS = True` when using PgBouncer transaction pooling.
- `DIRECT_URL` (Migrations & Admin CLI): Supabase **Direct / Session Pooler** (port `5432`) using the migration owner role, used ONLY during `python manage.py migrate`.

## 3. Mandatory PostgreSQL RLS Pattern (via Django `RunSQL`)

Every tenant-owned table MUST enable and force RLS in a Django migration:

```python
migrations.RunSQL(
    sql="""
    ALTER TABLE menu_item ENABLE ROW LEVEL SECURITY;
    ALTER TABLE menu_item FORCE ROW LEVEL SECURITY;

    CREATE POLICY tenant_isolation_menu_item ON menu_item
      USING (
        venue_id = NULLIF(current_setting('app.current_venue_id', true), '')::uuid
        OR current_setting('app.is_platform_admin', true) = 'true'
      )
      WITH CHECK (
        venue_id = NULLIF(current_setting('app.current_venue_id', true), '')::uuid
        OR current_setting('app.is_platform_admin', true) = 'true'
      );
    """,
    reverse_sql="""
    DROP POLICY IF EXISTS tenant_isolation_menu_item ON menu_item;
    ALTER TABLE menu_item DISABLE ROW LEVEL SECURITY;
    """,
)
```

- **Critical**: Create `app_user` with `NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS` so PostgreSQL enforces RLS on every Django runtime query.

## 4. Supabase Storage Conventions (`media` table)

- Bucket: `venue-media` (public read via Supabase CDN for menu/site images; authenticated write only from Django via `django-storages[s3]` using Supabase's S3-compatible endpoint).
- Path convention:
  - Original/optimized: `venues/{venue_id}/{media_id}/main.webp`
  - Thumbnail: `venues/{venue_id}/{media_id}/thumb.webp`
- Always convert uploads to WebP and generate `thumb_key` (~300px wide) using `Pillow` before storing.

## 5. IDE Database Connection Tools

1. **Antigravity Supabase MCP Plugin**: Install the official **Supabase** plugin from the Agent Marketplace so Antigravity can inspect tables, check RLS/security advisors, and verify migrations directly.
2. **Local PostgreSQL (Docker / Supabase CLI)**: Run `supabase start` (or `docker compose up db redis`) locally so `manage.py migrate` and `pytest-django` RLS tests never touch production.
3. **IDE SQL Client**: Use the recommended `cweijan.vscode-postgresql-client2` extension in `.vscode/extensions.json` to browse tables and test `EXPLAIN ANALYZE` queries.

## 6. Verification Steps

After any Django migration:
1. Run `python manage.py makemigrations --check --dry-run` (ensure no unmigrated model changes).
2. Run `python manage.py migrate` against local Postgres.
3. Verify RLS is enabled on all tenant tables:
   ```sql
   SELECT tablename, rowsecurity FROM pg_tables WHERE schemaname = 'public' ORDER BY tablename;
   ```
4. Run `pytest tests/test_tenant_isolation.py`.
