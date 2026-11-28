"""Pure unit tests for the Tablewise Points Loyalty & Private Feedback domain."""

import re

from apps.core.management.commands.seed_defaults import DEFAULT_PLANS
from apps.loyalty.models import (
    LoyaltyProgram,
    LoyaltyRewardTier,
    PointsTransaction,
    PrivateFeedback,
    generate_referral_code,
)
from apps.loyalty.serializers import (
    LoyaltyProgramSerializer,
    LoyaltyRewardTierSerializer,
    PointsTransactionSerializer,
    PrivateFeedbackSerializer,
)


def test_generate_referral_code_format_and_randomness():
    codes = {generate_referral_code() for _ in range(50)}
    assert len(codes) == 50
    for code in codes:
        assert re.match(r"^TW-[0-9A-F]{6}$", code)


def test_points_transaction_serializer_blocks_self_confirmation():
    """Anti-fraud invariant: status and confirmed_by_id MUST remain read-only."""
    ser = PointsTransactionSerializer()
    assert ser.fields["status"].read_only is True
    assert ser.fields["confirmed_by_id"].read_only is True
    assert ser.fields["venue_id"].read_only is True


def test_points_transaction_kinds_exclude_google_reviews_and_social_follows():
    """Google Maps UGC compliance: never reward reviews or social follows."""
    kinds = set(PointsTransaction.Kind.values)
    for forbidden in ("google_review", "review", "instagram", "facebook", "follow"):
        assert forbidden not in kinds
    assert {"visit", "purchase", "referral", "survey", "event", "redeem"}.issubset(kinds)


def test_loyalty_program_serializer_exposes_configurable_rules():
    ser = LoyaltyProgramSerializer(
        data={
            "is_active": True,
            "mode": LoyaltyProgram.Mode.POINTS,
            "points_per_visit": 5,
            "points_per_purchase": 20,
            "points_per_referral": 30,
            "points_per_survey": 5,
            "points_per_event": 10,
            "points_expiry_days": 180,
        }
    )
    assert ser.is_valid(), ser.errors
    assert ser.fields["venue_id"].read_only is True


def test_reward_tier_and_private_feedback_serializers():
    tier_ser = LoyaltyRewardTierSerializer(
        data={"title_fr": "1 café offert", "title_ar": "قهوة مجانية", "points_cost": 200}
    )
    assert tier_ser.is_valid(), tier_ser.errors
    assert tier_ser.fields["venue_id"].read_only is True
    assert LoyaltyRewardTier._meta.db_table == "loyalty_reward_tiers"

    fb_ser = PrivateFeedbackSerializer(
        data={
            "overall_rating": 5,
            "service_rating": 5,
            "food_rating": 4,
            "comment": "Très bon accueil !",
        }
    )
    assert fb_ser.is_valid(), fb_ser.errors
    assert fb_ser.fields["venue_id"].read_only is True
    assert fb_ser.fields["customer_id"].read_only is True
    assert PrivateFeedback._meta.db_table == "private_feedback"


def test_commercial_plans_seed_includes_starter_business_premium():
    plan_codes = {p["code"] for p in DEFAULT_PLANS}
    assert {"starter", "business", "premium"}.issubset(plan_codes)
