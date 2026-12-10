from django.db.models import Q, Sum
from django.utils import timezone
from rest_framework import serializers

from .models import (
    Customer,
    ItemRating,
    LoyaltyProgram,
    LoyaltyRewardTier,
    PointsTransaction,
    PrivateFeedback,
    Reward,
    Visit,
)


def get_customer_points_balance(venue_id, customer_id) -> int:
    """Compute authoritative non-expired confirmed points balance from the ledger."""
    now = timezone.now()
    agg = (
        PointsTransaction.objects.for_venue(venue_id)
        .filter(
            customer_id=customer_id,
            status=PointsTransaction.Status.CONFIRMED,
        )
        .filter(Q(expires_at__isnull=True) | Q(expires_at__gt=now))
        .aggregate(total=Sum("delta"))
    )
    return max(0, int(agg["total"] or 0))


class CustomerSerializer(serializers.ModelSerializer):
    points_balance = serializers.SerializerMethodField()
    visits_count = serializers.SerializerMethodField()
    referrals_count = serializers.SerializerMethodField()

    class Meta:
        model = Customer
        fields = [
            "id",
            "venue_id",
            "phone_e164",
            "marketing_opt_in",
            "referral_code",
            "last_visit_at",
            "points_balance",
            "visits_count",
            "referrals_count",
            "created_at",
        ]
        read_only_fields = [
            "id",
            "venue_id",
            "referral_code",
            "last_visit_at",
            "points_balance",
            "visits_count",
            "referrals_count",
            "created_at",
        ]

    def get_points_balance(self, obj: Customer) -> int:
        return get_customer_points_balance(obj.venue_id, obj.id)

    def get_visits_count(self, obj: Customer) -> int:
        return (
            Visit.objects.for_venue(obj.venue_id)
            .filter(customer_id=obj.id, status=Visit.Status.CONFIRMED)
            .count()
            + PointsTransaction.objects.for_venue(obj.venue_id)
            .filter(
                customer_id=obj.id,
                status=PointsTransaction.Status.CONFIRMED,
                kind__in=[
                    PointsTransaction.Kind.VISIT,
                    PointsTransaction.Kind.PURCHASE,
                ],
            )
            .count()
        )

    def get_referrals_count(self, obj: Customer) -> int:
        return Customer.objects.for_venue(obj.venue_id).filter(referred_by_id=obj.id).count()


class LoyaltyProgramSerializer(serializers.ModelSerializer):
    class Meta:
        model = LoyaltyProgram
        fields = [
            "venue_id",
            "is_active",
            "mode",
            "stamps_required",
            "reward_text",
            "points_per_visit",
            "points_per_purchase",
            "points_per_referral",
            "points_per_follow",
            "points_per_google_review",
            "points_per_survey",
            "points_per_event",
            "points_expiry_days",
            "updated_at",
        ]
        read_only_fields = ["venue_id", "updated_at"]


class LoyaltyRewardTierSerializer(serializers.ModelSerializer):
    class Meta:
        model = LoyaltyRewardTier
        fields = [
            "id",
            "venue_id",
            "title_fr",
            "title_ar",
            "points_cost",
            "is_active",
            "sort_order",
            "created_at",
        ]
        read_only_fields = ["id", "venue_id", "created_at"]


class PointsTransactionSerializer(serializers.ModelSerializer):
    customer_phone = serializers.CharField(source="customer.phone_e164", read_only=True)
    reward_title = serializers.CharField(source="reward_tier.title_fr", read_only=True, default="")

    class Meta:
        model = PointsTransaction
        fields = [
            "id",
            "venue_id",
            "customer_id",
            "customer_phone",
            "reward_tier_id",
            "reward_title",
            "delta",
            "kind",
            "status",
            "confirmed_by_id",
            "note",
            "expires_at",
            "created_at",
        ]
        read_only_fields = [
            "id",
            "venue_id",
            "customer_phone",
            "reward_title",
            "status",
            "confirmed_by_id",
            "created_at",
        ]


class PrivateFeedbackSerializer(serializers.ModelSerializer):
    customer_phone = serializers.CharField(
        source="customer.phone_e164", read_only=True, default=""
    )

    class Meta:
        model = PrivateFeedback
        fields = [
            "id",
            "venue_id",
            "customer_id",
            "customer_phone",
            "overall_rating",
            "service_rating",
            "food_rating",
            "comment",
            "created_at",
        ]
        read_only_fields = ["id", "venue_id", "customer_id", "customer_phone", "created_at"]


class VisitSerializer(serializers.ModelSerializer):
    """
    `status` and `confirmed_by` are read-only here so customers can NEVER
    self-confirm loyalty stamps. Staff confirmation must use a dedicated
    authenticated staff/owner endpoint.
    """

    class Meta:
        model = Visit
        fields = [
            "id",
            "venue_id",
            "customer_id",
            "tag_id",
            "status",
            "confirmed_by_id",
            "created_at",
        ]
        read_only_fields = [
            "id",
            "venue_id",
            "status",
            "confirmed_by_id",
            "created_at",
        ]


class RewardSerializer(serializers.ModelSerializer):
    class Meta:
        model = Reward
        fields = [
            "id",
            "venue_id",
            "customer_id",
            "redeemed_at",
            "redeemed_by_id",
            "created_at",
        ]
        read_only_fields = [
            "id",
            "venue_id",
            "redeemed_at",
            "redeemed_by_id",
            "created_at",
        ]


class ItemRatingSerializer(serializers.ModelSerializer):
    class Meta:
        model = ItemRating
        fields = ["id", "venue_id", "item_id", "customer_id", "rating", "created_at"]
        read_only_fields = ["id", "venue_id", "customer_id", "created_at"]

    def validate_rating(self, value: int) -> int:
        if not 1 <= value <= 5:
            raise serializers.ValidationError("rating must be between 1 and 5.")
        return value
