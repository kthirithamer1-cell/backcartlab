"""
Layer 2 Integration Tests: Mandatory Multi-Tenant Isolation & PostgreSQL RLS.

Proves that:
1. Venue A's owner cannot read, update, or delete ANY Venue B resource via API.
2. Venue A's owner cannot inject Venue B foreign keys (menu_id, category_id, media_id, item_id).
3. PostgreSQL Row Level Security (FORCE ROW LEVEL SECURITY) under a non-BYPASSRLS
   role (`app_user`) isolates rows even on raw `SELECT *` without a `WHERE` clause.
"""

import pytest
from django.db import connection, transaction
from django.urls import reverse

from apps.core.tenancy import tenant_db_context

pytestmark = [pytest.mark.integration, pytest.mark.django_db]


@pytest.mark.parametrize(
    "url_name",
    [
        "venue-members-list",
        "venue-media-list",
        "venue-menus-list",
        "venue-categories-list",
        "venue-items-list",
        "venue-sections-list",
        "venue-links-list",
        "venue-tags-list",
        "venue-customers-list",
        "venue-visits-list",
        "venue-rewards-list",
        "venue-ratings-list",
        "venue-orders-list",
        "venue-invoices-list",
        "venue-payments-list",
        "venue-stats",
    ],
)
def test_owner_a_cannot_access_venue_b_endpoints(dual_tenants, url_name):
    url = reverse(url_name, kwargs={"venue_id": dual_tenants.b.venue.id})
    resp = dual_tenants.a.owner_client.get(url)
    assert resp.status_code == 403


def test_owner_a_cannot_read_or_delete_venue_b_item_under_venue_a_url(dual_tenants):
    item_b_url = reverse(
        "venue-items-detail",
        kwargs={"venue_id": dual_tenants.a.venue.id, "pk": dual_tenants.b.item.id},
    )
    assert dual_tenants.a.owner_client.get(item_b_url).status_code == 404
    assert dual_tenants.a.owner_client.patch(item_b_url, {"price": "1.00"}).status_code == 404
    assert dual_tenants.a.owner_client.delete(item_b_url).status_code == 404


def test_owner_a_cannot_inject_venue_b_foreign_keys(dual_tenants):
    a = dual_tenants.a
    b = dual_tenants.b

    # 1. Try creating a Category in Venue A referencing Venue B's menu_id
    cat_url = reverse("venue-categories-list", kwargs={"venue_id": a.venue.id})
    resp = a.owner_client.post(
        cat_url, {"menu_id": str(b.menu.id), "sort_order": 1}, format="json"
    )
    assert resp.status_code == 400
    assert "menu_id" in resp.data

    # 2. Try creating an Item in Venue A referencing Venue B's category_id
    item_url = reverse("venue-items-list", kwargs={"venue_id": a.venue.id})
    resp = a.owner_client.post(
        item_url,
        {"category_id": str(b.category.id), "price": "15.00"},
        format="json",
    )
    assert resp.status_code == 400
    assert "category_id" in resp.data

    # 3. Try attaching Venue B's media to Venue A's item
    attach_url = reverse(
        "venue-items-attach-media",
        kwargs={"venue_id": a.venue.id, "pk": a.item.id},
    )
    resp = a.owner_client.post(
        attach_url, {"media_id": str(b.media.id), "is_primary": True}, format="json"
    )
    assert resp.status_code == 400
    assert "media_id" in resp.data


def test_public_events_and_ratings_block_cross_venue_item_ids(dual_tenants, anon_client):
    a = dual_tenants.a
    b = dual_tenants.b

    events_url = reverse("public-venue-events", kwargs={"slug": a.venue.slug})
    resp = anon_client.post(
        events_url,
        {"kind": "item_view", "item_id": str(b.item.id)},
        format="json",
    )
    assert resp.status_code == 400
    assert "item_id" in resp.data

    rating_url = reverse("public-item-rating", kwargs={"slug": a.venue.slug})
    resp = anon_client.post(
        rating_url,
        {"phone_e164": "+212611112222", "item_id": str(b.item.id), "rating": 5},
        format="json",
    )
    assert resp.status_code == 400
    assert "item_id" in resp.data


@pytest.mark.rls
def test_postgres_rls_enforces_isolation_without_where_clause(dual_tenants):
    """
    Verifies PostgreSQL FORCE ROW LEVEL SECURITY under a non-BYPASSRLS role.
    Even an accidental raw `SELECT id FROM items` with NO `WHERE` clause
    returns strictly the active tenant's rows.
    """
    a = dual_tenants.a
    b = dual_tenants.b

    with transaction.atomic():
        with connection.cursor() as cursor:
            cursor.execute(
                """
                DO $$
                BEGIN
                    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'scanqr_rls_test_role') THEN
                        CREATE ROLE scanqr_rls_test_role NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS;
                    END IF;
                END
                $$;
                GRANT USAGE ON SCHEMA public TO scanqr_rls_test_role;
                GRANT SELECT, INSERT, UPDATE, DELETE ON items TO scanqr_rls_test_role;
                """
            )

    with tenant_db_context(a.venue.id):
        with connection.cursor() as cursor:
            cursor.execute("SET LOCAL ROLE scanqr_rls_test_role;")
            cursor.execute("SELECT id FROM items;")
            visible_ids = {row[0] for row in cursor.fetchall()}

    assert a.item.id in visible_ids
    assert b.item.id not in visible_ids
    assert len(visible_ids) == 1
