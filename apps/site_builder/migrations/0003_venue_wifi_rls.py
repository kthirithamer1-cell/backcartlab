"""Enable and force PostgreSQL Row Level Security (RLS) on `venue_wifi`."""

from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [
        ("site_builder", "0002_venuewifi"),
    ]

    operations = [
        migrations.RunSQL(
            sql="""
            ALTER TABLE venue_wifi ENABLE ROW LEVEL SECURITY;
            ALTER TABLE venue_wifi FORCE ROW LEVEL SECURITY;
            DROP POLICY IF EXISTS tenant_isolation_venue_wifi ON venue_wifi;
            CREATE POLICY tenant_isolation_venue_wifi ON venue_wifi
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
            DROP POLICY IF EXISTS tenant_isolation_venue_wifi ON venue_wifi;
            ALTER TABLE venue_wifi NO FORCE ROW LEVEL SECURITY;
            ALTER TABLE venue_wifi DISABLE ROW LEVEL SECURITY;
            """,
        )
    ]
