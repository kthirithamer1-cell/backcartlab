"""Unit tests for the unified Results & ROI Summary endpoint."""

from django.urls import reverse

from apps.tracking.views import _calc_growth


def test_results_summary_url_resolves():
    url = reverse(
        "venue-results-summary",
        kwargs={"venue_id": "11111111-1111-1111-1111-111111111111"},
    )
    assert url == "/api/venues/11111111-1111-1111-1111-111111111111/results-summary/"


def test_calc_growth_handles_zero_and_positive_periods():
    assert _calc_growth(10, 0) == {"pct": None, "status": "new"}
    assert _calc_growth(0, 0) == {"pct": None, "status": "none"}
    assert _calc_growth(15, 10) == {"pct": 50, "status": "up"}
    assert _calc_growth(5, 10) == {"pct": -50, "status": "down"}
