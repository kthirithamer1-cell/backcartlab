"""Layer 4 Integration Tests: End-to-End QR/NFC, Menu RTL, Kitchen State Machine & Stats."""

import pytest
from django.urls import reverse

from apps.core.models import Venue
from apps.orders.models import Order
from tests.factories import OrderFactory

pytestmark = [pytest.mark.integration, pytest.mark.django_db]


def test_qr_tag_scan_logs_scan_and_blocks_suspended_venue(dual_tenants, anon_client):
    a = dual_tenants.a
    scan_url = reverse("public-tag-scan", kwargs={"code": a.tag.code})

    resp = anon_client.post(scan_url, {"source": "qr"}, format="json")
    assert resp.status_code == 201
    assert resp.data["venue_slug"] == a.venue.slug
    assert resp.data["open_section"] == "menu"

    # Suspend venue -> scan must return 404
    a.venue.status = Venue.Status.SUSPENDED
    a.venue.save(update_fields=["status"])
    assert anon_client.post(scan_url, {"source": "qr"}, format="json").status_code == 404


def test_public_menu_returns_arabic_rtl_and_fallback(dual_tenants, anon_client):
    a = dual_tenants.a
    menu_url = reverse("public-venue-menu", kwargs={"slug": a.venue.slug})

    ar_resp = anon_client.get(f"{menu_url}?lang=ar")
    assert ar_resp.status_code == 200
    assert ar_resp.data["dir"] == "rtl"
    assert ar_resp.data["menus"][0]["categories"][0]["name"] == "مشروبات"

    # Requesting missing language 'en' falls back cleanly to venue.default_lang ('ar')
    en_resp = anon_client.get(f"{menu_url}?lang=en")
    assert en_resp.status_code == 200
    assert en_resp.data["dir"] == "ltr"
    assert en_resp.data["menus"][0]["categories"][0]["name"] == "مشروبات"


def test_kitchen_order_state_machine_enforces_valid_transitions(dual_tenants):
    a = dual_tenants.a
    order = OrderFactory(venue=a.venue, status=Order.Status.PENDING)
    status_url = reverse(
        "venue-orders-update-status",
        kwargs={"venue_id": a.venue.id, "pk": order.id},
    )

    # Invalid jump: pending -> served
    assert a.staff_client.patch(status_url, {"status": "served"}, format="json").status_code == 400

    # Valid path: pending -> confirmed -> preparing -> ready -> served
    for next_state in ("confirmed", "preparing", "ready", "served"):
        resp = a.staff_client.patch(status_url, {"status": next_state}, format="json")
        assert resp.status_code == 200
        assert resp.data["status"] == next_state

    # Terminal state: served -> cancelled must fail
    assert a.staff_client.patch(status_url, {"status": "cancelled"}, format="json").status_code == 400


def test_venue_stats_counts_only_own_scans_and_events(dual_tenants, anon_client):
    a = dual_tenants.a
    b = dual_tenants.b

    # 2 scans for A, 1 scan for B
    anon_client.post(reverse("public-tag-scan", kwargs={"code": a.tag.code}), {}, format="json")
    anon_client.post(reverse("public-tag-scan", kwargs={"code": a.tag.code}), {}, format="json")
    anon_client.post(reverse("public-tag-scan", kwargs={"code": b.tag.code}), {}, format="json")

    stats_url = reverse("venue-stats", kwargs={"venue_id": a.venue.id})
    resp = a.owner_client.get(f"{stats_url}?days=30")
    assert resp.status_code == 200
    assert resp.data["total_scans"] == 2
