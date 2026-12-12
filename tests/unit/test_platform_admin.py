"""Unit tests for the Platform Admin Dashboard APIs & permissions."""

import uuid

from django.urls import reverse

from apps.core.admin_views import (
    AdminAuditFeedView,
    AdminOverviewView,
    AdminUserViewSet,
    AdminVenueViewSet,
)
from apps.core.permissions import IsPlatformAdmin


def test_platform_admin_urls_resolve():
    assert reverse("admin-overview") == "/api/admin/overview/"
    assert reverse("admin-audit-logs") == "/api/admin/audit-logs/"
    assert reverse("admin-users-list") == "/api/admin/users/"

    vid = uuid.uuid4()
    assert (
        reverse("admin-venues-activate-loyalty-trial", kwargs={"pk": vid})
        == f"/api/admin/venues/{vid}/activate-loyalty-trial/"
    )


def test_platform_admin_views_require_is_platform_admin():
    for view_cls in (
        AdminOverviewView,
        AdminAuditFeedView,
        AdminUserViewSet,
        AdminVenueViewSet,
    ):
        assert IsPlatformAdmin in view_cls.permission_classes
