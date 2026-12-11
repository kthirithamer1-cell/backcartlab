"""Unit tests for the unified owner dashboard notifications endpoint."""

import uuid

from django.urls import reverse


def test_venue_notifications_url_resolves():
    vid = uuid.uuid4()
    url = reverse("venue-notifications", kwargs={"venue_id": vid})
    assert url == f"/api/venues/{vid}/notifications/"
