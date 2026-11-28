"""
Layer 3 Integration Tests: JWT Authentication, Refresh Rotation, Blacklist Revocation,
Cross-Tenant Bearer Isolation, CORS Headers, OpenAPI Schema & Seed Command.
"""

import pytest
from django.core.management import call_command
from django.urls import reverse
from rest_framework.test import APIClient

from apps.core.models import Plan, SiteTheme

pytestmark = [pytest.mark.integration, pytest.mark.django_db]


def test_register_issues_jwt_pair_and_authenticates_bearer_requests(anon_client):
    call_command("seed_defaults")

    reg_url = reverse("auth-register")
    resp = anon_client.post(
        reg_url,
        {
            "phone_e164": "+212612345678",
            "email": "owner-jwt@scanqr.test",
            "password": "StrongJwtPassword!2026",
            "venue_name": "Cafe Atlas",
            "venue_slug": "cafe-atlas",
        },
        format="json",
    )
    assert resp.status_code == 201, resp.data
    assert "access" in resp.data["tokens"]
    assert "refresh" in resp.data["tokens"]
    assert resp.data["venue"]["slug"] == "cafe-atlas"

    # Use a fresh stateless client with ONLY the Bearer token (no session cookie!)
    jwt_client = APIClient()
    jwt_client.credentials(HTTP_AUTHORIZATION=f"Bearer {resp.data['tokens']['access']}")

    me_resp = jwt_client.get(reverse("auth-me"))
    assert me_resp.status_code == 200
    assert me_resp.data["user"]["phone_e164"] == "+212612345678"
    assert len(me_resp.data["memberships"]) == 1

    venues_resp = jwt_client.get(reverse("me-venues"))
    assert venues_resp.status_code == 200
    assert venues_resp.data["count"] == 1


def test_login_jwt_refresh_rotation_and_logout_blacklist(dual_tenants):
    owner_a = dual_tenants.a.owner
    login_client = APIClient()

    # Wrong password -> 401
    bad_resp = login_client.post(
        reverse("auth-login"),
        {"phone_e164": owner_a.phone_e164, "password": "WrongPassword!123"},
        format="json",
    )
    assert bad_resp.status_code == 401

    # Valid login -> returns JWT pair
    ok_resp = login_client.post(
        reverse("auth-login"),
        {"phone_e164": owner_a.phone_e164, "password": "StrongPass!2026"},
        format="json",
    )
    assert ok_resp.status_code == 200
    access_1 = ok_resp.data["tokens"]["access"]
    refresh_1 = ok_resp.data["tokens"]["refresh"]

    # Refresh rotates refresh token and blacklists refresh_1
    refresh_url = reverse("auth-token-refresh")
    rot_resp = APIClient().post(refresh_url, {"refresh": refresh_1}, format="json")
    assert rot_resp.status_code == 200
    access_2 = rot_resp.data["access"]
    refresh_2 = rot_resp.data["refresh"]
    assert refresh_2 != refresh_1

    # Replaying old blacklisted refresh_1 MUST fail with 401
    replay_resp = APIClient().post(refresh_url, {"refresh": refresh_1}, format="json")
    assert replay_resp.status_code == 401

    # Logout blacklists refresh_2 so it can never be reused
    logout_client = APIClient()
    logout_client.credentials(HTTP_AUTHORIZATION=f"Bearer {access_2}")
    out_resp = logout_client.post(
        reverse("auth-logout"), {"refresh": refresh_2}, format="json"
    )
    assert out_resp.status_code == 200

    after_logout_refresh = APIClient().post(
        refresh_url, {"refresh": refresh_2}, format="json"
    )
    assert after_logout_refresh.status_code == 401

    # Deactivating user immediately blocks even an unexpired access token
    owner_a.is_active = False
    owner_a.save(update_fields=["is_active"])
    blocked_client = APIClient()
    blocked_client.credentials(HTTP_AUTHORIZATION=f"Bearer {access_1}")
    assert blocked_client.get(reverse("auth-me")).status_code == 401


def test_jwt_bearer_token_enforces_cross_tenant_isolation(dual_tenants):
    a = dual_tenants.a
    b = dual_tenants.b

    login_resp = APIClient().post(
        reverse("auth-login"),
        {"phone_e164": a.owner.phone_e164, "password": "StrongPass!2026"},
        format="json",
    )
    token_a = login_resp.data["tokens"]["access"]

    jwt_client = APIClient()
    jwt_client.credentials(HTTP_AUTHORIZATION=f"Bearer {token_a}")

    # Can access own Venue A items
    url_a = reverse("venue-items-list", kwargs={"venue_id": a.venue.id})
    assert jwt_client.get(url_a).status_code == 200

    # Blocked from Venue B items with 403
    url_b = reverse("venue-items-list", kwargs={"venue_id": b.venue.id})
    assert jwt_client.get(url_b).status_code == 403


def test_cors_header_and_openapi_schema_and_seed_idempotency(anon_client):
    # CORS header returned for allowed subdomain origin
    resp = anon_client.get(
        reverse("api-health"),
        HTTP_ORIGIN="http://cafe-atlas.localhost:3000",
    )
    assert resp.status_code == 200
    assert resp["Access-Control-Allow-Origin"] == "http://cafe-atlas.localhost:3000"

    # Untrusted origin receives no Access-Control-Allow-Origin header
    bad_cors = anon_client.get(
        reverse("api-health"),
        HTTP_ORIGIN="https://evil.example.com",
    )
    assert "Access-Control-Allow-Origin" not in bad_cors

    # OpenAPI schema endpoint works
    schema_resp = anon_client.get(reverse("api-schema"))
    assert schema_resp.status_code == 200

    # seed_defaults is idempotent
    call_command("seed_defaults")
    call_command("seed_defaults")
    assert Plan.objects.filter(code__in=["starter", "growth", "pro"]).count() == 3
    assert SiteTheme.objects.filter(code__in=["classic", "modern"]).count() == 2
