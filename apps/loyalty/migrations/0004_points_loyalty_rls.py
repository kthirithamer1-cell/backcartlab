"""Enable and FORCE PostgreSQL Row Level Security on new loyalty & feedback tables."""

from django.db import migrations

NEW_TENANT_TABLES = (
    "loyalty_reward_tiers",
    "points_transactions",
    "private_feedback",
)


def _forward_sql() -> str:
    stmts: list[str] = []
    for table in NEW_TENANT_TABLES:
        stmts.append(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY;")
        stmts.append(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY;")
        stmts.append(f"DROP POLICY IF EXISTS tenant_isolation_{table} ON {table};")
        stmts.append(
            f"""
            CREATE POLICY tenant_isolation_{table} ON {table}
            USING (
                current_setting('app.is_platform_admin', true) = 'true'
                OR venue_id::text = current_setting('app.current_venue_id', true)
            )
            WITH CHECK (
                current_setting('app.is_platform_admin', true) = 'true'
                OR venue_id::text = current_setting('app.current_venue_id', true)
            );
            """
        )
    return "\n".join(stmts)


def _reverse_sql() -> str:
    stmts: list[str] = []
    for table in NEW_TENANT_TABLES:
        stmts.append(f"DROP POLICY IF EXISTS tenant_isolation_{table} ON {table};")
        stmts.append(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY;")
    return "\n".join(stmts)


class Migration(migrations.Migration):
    dependencies = [
        ("loyalty", "0003_customer_referral_code_customer_referred_by_and_more"),
    ]

    operations = [
        migrations.RunSQL(sql=_forward_sql(), reverse_sql=_reverse_sql()),
    ]
