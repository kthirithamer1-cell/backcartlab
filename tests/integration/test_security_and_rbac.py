"""
Layer 3 Integration Tests: Auth, RBAC, Server-Side Pricing, Loyalty Fraud & Cash Billing.
"""

from decimal import Decimal

import pytest
from django.urls import reverse
from freezegun import freeze_time

from apps.billing.models import Invoice, Payment
from apps.core.models import User
from apps.loyalty.models import Reward, Visit
from apps.orders.models import Order
from tests.factories import ItemFactory, ItemVariantFactory, RewardFactory, VisitFactory

pytestmark = [pytest.mark.integration, pytest.mark.django_db]


def test_register_cannot_escalate_to_platform_admin(anon_client):
    url = reverse("auth-register")
    resp = anon_client.post(
        url,
        {
            "phone_e164": "+212699887766",
            "email": "attacker@example.com",
            "password": "VeryStrongPassword!2026",
            "is_platform_admin": True,
        },
        format="json",
    )
    assert resp.status_code == 201
    user = User.objects.get(phone_e164="+212699887766")
    assert user.is_platform_admin is False
    assert user.is_staff is False
    assert "password" not in resp.data["user"]


def test_staff_vs_owner_rbac_matrix(dual_tenants):
    a = dual_tenants.a

    # Staff CAN toggle item availability
    toggle_url = reverse(
        "venue-items-toggle-availability",
        kwargs={"venue_id": a.venue.id, "pk": a.item.id},
    )
    assert a.staff_client.post(toggle_url).status_code == 200

    # Staff CANNOT update venue settings, edit item price, manage members, or read invoices
    venue_url = reverse("venue-detail", kwargs={"venue_id": a.venue.id})
    assert a.staff_client.patch(venue_url, {"name": "Hacked"}).status_code == 403

    item_url = reverse("venue-items-detail", kwargs={"venue_id": a.venue.id, "pk": a.item.id})
    assert a.staff_client.patch(item_url, {"price": "1.00"}).status_code == 403

    members_url = reverse("venue-members-list", kwargs={"venue_id": a.venue.id})
    assert a.staff_client.get(members_url).status_code == 403

    invoices_url = reverse("venue-invoices-list", kwargs={"venue_id": a.venue.id})
    assert a.staff_client.get(invoices_url).status_code == 403

    # Owner CAN read invoices, but CANNOT create/delete invoices or hit /api/admin/*
    assert a.owner_client.get(invoices_url).status_code == 200
    assert a.owner_client.post(invoices_url, {"amount": "1.00"}).status_code == 405
    assert a.owner_client.get(reverse("admin-venues-list")).status_code == 403


def test_order_creation_ignores_client_tampered_price_and_rejects_unavailable(
    dual_tenants, anon_client
):
    a = dual_tenants.a
    variant = ItemVariantFactory(venue=a.venue, item=a.item, price=Decimal("40.00"))
    unavailable_item = ItemFactory(
        venue=a.venue, category=a.category, price=Decimal("10.00"), is_available=False
    )

    order_url = reverse("public-venue-order-create", kwargs={"slug": a.venue.slug})

    # Tampered unit_price & total MUST be ignored; server computes 2 * 40.00 = 80.00
    resp = anon_client.post(
        order_url,
        {
            "table_label": "T7",
            "total": "0.01",
            "items": [
                {
                    "item_id": str(a.item.id),
                    "variant_id": str(variant.id),
                    "quantity": 2,
                    "unit_price": "0.00",
                }
            ],
        },
        format="json",
    )
    assert resp.status_code == 201, resp.data
    order = Order.objects.get(id=resp.data["id"])
    assert order.total == Decimal("80.00")
    assert order.order_items.first().unit_price == Decimal("40.00")

    # Unavailable item must be rejected
    bad_resp = anon_client.post(
        order_url,
        {"items": [{"item_id": str(unavailable_item.id), "quantity": 1}]},
        format="json",
    )
    assert bad_resp.status_code == 400


def test_loyalty_visit_cooldown_staff_confirmation_and_auto_reward(
    dual_tenants, anon_client
):
    a = dual_tenants.a
    # Program requires 2 confirmed stamps
    req_url = reverse("public-visit-request", kwargs={"slug": a.venue.slug})

    with freeze_time("2026-11-23 12:00:00"):
        r1 = anon_client.post(
            req_url, {"phone_e164": a.customer.phone_e164}, format="json"
        )
        assert r1.status_code == 201
        assert r1.data["status"] == Visit.Status.PENDING
        visit1_id = r1.data["id"]

        # Repeat request within 10 minutes returns existing pending visit (anti-spam)
        r1_dup = anon_client.post(
            req_url, {"phone_e164": a.customer.phone_e164}, format="json"
        )
        assert r1_dup.status_code == 200
        assert r1_dup.data["visit"]["id"] == visit1_id

    # Staff confirms visit 1 (1/2 stamps -> no reward yet)
    confirm_url_1 = reverse(
        "venue-visits-confirm", kwargs={"venue_id": a.venue.id, "pk": visit1_id}
    )
    c1 = a.staff_client.post(confirm_url_1)
    assert c1.status_code == 200
    assert c1.data["visit"]["status"] == Visit.Status.CONFIRMED
    assert c1.data["reward_issued"] is None

    # Confirming visit 2 (2/2 stamps -> Reward automatically minted!)
    visit2 = VisitFactory(venue=a.venue, customer=a.customer, status=Visit.Status.PENDING)
    confirm_url_2 = reverse(
        "venue-visits-confirm", kwargs={"venue_id": a.venue.id, "pk": visit2.id}
    )
    c2 = a.staff_client.post(confirm_url_2)
    assert c2.status_code == 200
    assert c2.data["reward_issued"] is not None
    reward_id = c2.data["reward_issued"]["id"]

    # Staff redeems reward; second redeem fails with 400
    redeem_url = reverse(
        "venue-rewards-redeem", kwargs={"venue_id": a.venue.id, "pk": reward_id}
    )
    assert a.staff_client.post(redeem_url).status_code == 200
    assert a.staff_client.post(redeem_url).status_code == 400
    assert Reward.objects.get(id=reward_id).redeemed_by_id == a.staff.id


def test_platform_admin_cash_payment_auto_marks_invoice_paid_and_is_append_only(
    dual_tenants, admin_client, platform_admin
):
    invoice = dual_tenants.a.invoice
    assert invoice.status == Invoice.Status.UNPAID

    pay_url = reverse("admin-payments-list")
    resp = admin_client.post(
        pay_url,
        {
            "invoice": str(invoice.id),
            "amount": "299.00",
            "receipt_no": "CASH-2026-999",
        },
        format="json",
    )
    assert resp.status_code == 201, resp.data
    payment = Payment.objects.get(id=resp.data["id"])
    assert payment.method == Payment.Method.CASH
    assert payment.received_by_id == platform_admin.id

    invoice.refresh_from_db()
    assert invoice.status == Invoice.Status.PAID

    # Paid invoice cannot be voided
    void_url = reverse("admin-invoices-void", kwargs={"pk": invoice.id})
    assert admin_client.post(void_url).status_code == 400

    # Payment audit trail is append-only (DELETE blocked)
    pay_detail = reverse("admin-payments-detail", kwargs={"pk": payment.id})
    assert admin_client.delete(pay_detail).status_code == 405
