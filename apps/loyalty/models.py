import secrets

from django.db import models
from django.db.models import Q

from apps.core.tenancy import TenantManager, TenantModel, TimestampedModel


def generate_referral_code() -> str:
    return f"TW-{secrets.token_hex(3).upper()}"


class Customer(TenantModel):
    phone_e164 = models.CharField(max_length=20)
    marketing_opt_in = models.BooleanField(default=False)
    last_visit_at = models.DateTimeField(null=True, blank=True)
    referral_code = models.CharField(max_length=16, blank=True, default="", db_index=True)
    referred_by = models.ForeignKey(
        "self",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="referrals",
    )

    class Meta:
        db_table = "customers"
        constraints = [
            models.UniqueConstraint(
                fields=["venue", "phone_e164"],
                name="uq_customers_venue_phone",
            )
        ]
        indexes = [
            models.Index(
                fields=["venue", "-last_visit_at"],
                name="idx_customers_venue_visit",
            ),
        ]

    def ensure_referral_code(self) -> str:
        if not self.referral_code:
            self.referral_code = generate_referral_code()
            self.save(update_fields=["referral_code", "updated_at"])
        return self.referral_code

    def __str__(self) -> str:
        return f"{self.phone_e164} ({self.venue_id})"


class LoyaltyProgram(TimestampedModel):
    class Mode(models.TextChoices):
        POINTS = "points", "Points"
        STAMPS = "stamps", "Stamps"

    venue = models.OneToOneField(
        "core.Venue",
        on_delete=models.CASCADE,
        primary_key=True,
        related_name="loyalty_program",
    )
    is_active = models.BooleanField(default=True)
    mode = models.CharField(max_length=16, choices=Mode.choices, default=Mode.POINTS)
    stamps_required = models.PositiveSmallIntegerField(default=10)
    reward_text = models.CharField(max_length=240, default="1 café offert")
    points_per_visit = models.PositiveSmallIntegerField(default=5)
    points_per_purchase = models.PositiveSmallIntegerField(default=20)
    points_per_referral = models.PositiveSmallIntegerField(default=30)
    points_per_follow = models.PositiveSmallIntegerField(default=10)
    points_per_google_review = models.PositiveSmallIntegerField(default=15)
    points_per_survey = models.PositiveSmallIntegerField(default=5)
    points_per_event = models.PositiveSmallIntegerField(default=10)
    points_expiry_days = models.PositiveSmallIntegerField(default=180)

    objects = TenantManager()

    class Meta:
        db_table = "loyalty_programs"


class LoyaltyRewardTier(TenantModel):
    title_fr = models.CharField(max_length=160)
    title_ar = models.CharField(max_length=160, blank=True, default="")
    points_cost = models.PositiveIntegerField(default=200)
    is_active = models.BooleanField(default=True)
    sort_order = models.IntegerField(default=0)

    class Meta:
        db_table = "loyalty_reward_tiers"
        ordering = ["points_cost", "sort_order", "created_at"]
        indexes = [
            models.Index(
                fields=["venue", "is_active", "points_cost"],
                name="idx_reward_tiers_venue_cost",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.title_fr} ({self.points_cost} pts)"


class PointsTransaction(TenantModel):
    class Kind(models.TextChoices):
        VISIT = "visit", "Visit"
        PURCHASE = "purchase", "Purchase"
        REFERRAL = "referral", "Referral"
        FOLLOW = "follow", "Follow réseau"
        GOOGLE_REVIEW = "google_review", "Avis Google Maps"
        SURVEY = "survey", "Survey"
        EVENT = "event", "Event"
        REDEEM = "redeem", "Redeem"
        EXPIRY = "expiry", "Expiry"

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        CONFIRMED = "confirmed", "Confirmed"
        REJECTED = "rejected", "Rejected"

    customer = models.ForeignKey(
        Customer,
        on_delete=models.CASCADE,
        related_name="points_transactions",
    )
    reward_tier = models.ForeignKey(
        LoyaltyRewardTier,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="transactions",
    )
    delta = models.IntegerField()
    kind = models.CharField(max_length=20, choices=Kind.choices)
    status = models.CharField(
        max_length=16,
        choices=Status.choices,
        default=Status.PENDING,
    )
    confirmed_by = models.ForeignKey(
        "core.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="confirmed_points",
    )
    note = models.CharField(max_length=240, blank=True, default="")
    expires_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "points_transactions"
        ordering = ["-created_at"]
        indexes = [
            models.Index(
                fields=["venue", "customer", "status", "-created_at"],
                name="idx_pts_tx_venue_cust_status",
            ),
            models.Index(
                fields=["venue", "status", "-created_at"],
                name="idx_pts_tx_venue_status",
            ),
        ]


class PrivateFeedback(TenantModel):
    customer = models.ForeignKey(
        Customer,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="feedbacks",
    )
    overall_rating = models.SmallIntegerField()
    service_rating = models.SmallIntegerField(null=True, blank=True)
    food_rating = models.SmallIntegerField(null=True, blank=True)
    comment = models.TextField(blank=True, default="")

    class Meta:
        db_table = "private_feedback"
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(
                condition=Q(overall_rating__gte=1, overall_rating__lte=5),
                name="chk_private_feedback_overall_1_5",
            ),
        ]
        indexes = [
            models.Index(
                fields=["venue", "-created_at"],
                name="idx_private_feedback_venue",
            ),
        ]


class Visit(TenantModel):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        CONFIRMED = "confirmed", "Confirmed"
        REJECTED = "rejected", "Rejected"

    customer = models.ForeignKey(
        Customer,
        on_delete=models.CASCADE,
        related_name="visits",
    )
    tag = models.ForeignKey(
        "tracking.Tag",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="visits",
    )
    status = models.CharField(
        max_length=16,
        choices=Status.choices,
        default=Status.PENDING,
    )
    confirmed_by = models.ForeignKey(
        "core.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="confirmed_visits",
    )

    class Meta:
        db_table = "visits"
        indexes = [
            models.Index(
                fields=["venue", "status", "-created_at"],
                name="idx_visits_venue_status",
            ),
        ]


class Reward(TenantModel):
    customer = models.ForeignKey(
        Customer,
        on_delete=models.CASCADE,
        related_name="rewards",
    )
    redeemed_at = models.DateTimeField(null=True, blank=True)
    redeemed_by = models.ForeignKey(
        "core.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="redeemed_rewards",
    )

    class Meta:
        db_table = "rewards"
        indexes = [
            models.Index(
                fields=["venue", "customer", "redeemed_at"],
                name="idx_rewards_venue_customer",
            ),
        ]


class ItemRating(TenantModel):
    item = models.ForeignKey(
        "menu.Item",
        on_delete=models.CASCADE,
        related_name="ratings",
    )
    customer = models.ForeignKey(
        Customer,
        on_delete=models.CASCADE,
        related_name="ratings",
    )
    rating = models.SmallIntegerField()

    class Meta:
        db_table = "item_ratings"
        constraints = [
            models.CheckConstraint(
                condition=Q(rating__gte=1, rating__lte=5),
                name="chk_item_ratings_1_5",
            ),
            models.UniqueConstraint(
                fields=["venue", "item", "customer"],
                name="uq_item_ratings_venue_item_cust",
            ),
        ]
