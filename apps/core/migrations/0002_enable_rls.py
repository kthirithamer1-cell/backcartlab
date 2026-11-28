"""Enable and force PostgreSQL Row Level Security (RLS) on all ScanQR tables."""

from django.db import migrations

TENANT_TABLES = [
    # core
    "venue_members",
    # media_assets
    "media",
    # menu
    "menus",
    "categories",
    "category_translations",
    "items",
    "item_translations",
    "item_media",
    "item_variants",
    "item_variant_translations",
    # site_builder
    "site_sections",
    "site_section_translations",
    "section_media",
    "venue_links",
    "venue_locations",
    "opening_hours",
    # tracking
    "tags",
    "scans",
    "engagement_events",
    # loyalty
    "customers",
    "loyalty_programs",
    "visits",
    "rewards",
    "item_ratings",
    # orders
    "orders",
    "order_items",
    # billing
    "subscriptions",
    "invoices",
    "payments",
]

# Global/platform tables in `public` also get RLS enabled so Supabase's Data API
# (`anon`/`authenticated`) cannot read or mutate them unexpectedly.
PLATFORM_TABLES = [
    "plans",
    "site_themes",
    "venues",
    "users",
]


def _build_forward_sql() -> str:
    statements: list[str] = []
    for table in TENANT_TABLES:
        statements.append(
            f"""
            ALTER TABLE {table} ENABLE ROW LEVEL SECURITY;
            ALTER TABLE {table} FORCE ROW LEVEL SECURITY;
            DROP POLICY IF EXISTS tenant_isolation_{table} ON {table};
            CREATE POLICY tenant_isolation_{table} ON {table}
              USING (
                venue_id = NULLIF(current_setting('app.current_venue_id', true), '')::uuid
                OR current_setting('app.is_platform_admin', true) = 'true'
              )
              WITH CHECK (
                venue_id = NULLIF(current_setting('app.current_venue_id', true), '')::uuid
                OR current_setting('app.is_platform_admin', true) = 'true'
              );
            """
        )

    for table in PLATFORM_TABLES:
        statements.append(
            f"""
            ALTER TABLE {table} ENABLE ROW LEVEL SECURITY;
            """
        )
    return "\n".join(statements)


def _build_reverse_sql() -> str:
    statements: list[str] = []
    for table in TENANT_TABLES:
        statements.append(
            f"""
            DROP POLICY IF EXISTS tenant_isolation_{table} ON {table};
            ALTER TABLE {table} NO FORCE ROW LEVEL SECURITY;
            ALTER TABLE {table} DISABLE ROW LEVEL SECURITY;
            """
        )
    for table in PLATFORM_TABLES:
        statements.append(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY;")
    return "\n".join(statements)


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0001_initial"),
        ("media_assets", "0001_initial"),
        ("menu", "0001_initial"),
        ("site_builder", "0001_initial"),
        ("tracking", "0001_initial"),
        ("loyalty", "0002_initial"),
        ("orders", "0001_initial"),
        ("billing", "0002_initial"),
    ]

    operations = [
        migrations.RunSQL(
            sql=_build_forward_sql(),
            reverse_sql=_build_reverse_sql(),
        )
    ]
