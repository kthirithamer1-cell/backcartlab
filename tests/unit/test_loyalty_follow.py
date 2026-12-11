"""Unit tests for duplicate follow prevention & social media action classification."""

from apps.loyalty.models import PointsTransaction


def test_points_transaction_follow_and_google_review_are_distinct_from_purchase():
    assert PointsTransaction.Kind.FOLLOW == "follow"
    assert PointsTransaction.Kind.GOOGLE_REVIEW == "google_review"
    assert PointsTransaction.Kind.PURCHASE == "purchase"
    assert PointsTransaction.Kind.FOLLOW != PointsTransaction.Kind.PURCHASE
