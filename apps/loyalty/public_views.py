"""Customer-facing public loyalty wallet, points requests, private feedback & item rating views."""

import secrets
from datetime import timedelta

from django.db import transaction
from django.db.models import Avg, Count
from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.views import PublicVenueMixin
from apps.menu.models import Item
from apps.tracking.models import Tag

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
from .serializers import (
    CustomerSerializer,
    ItemRatingSerializer,
    LoyaltyProgramSerializer,
    LoyaltyRewardTierSerializer,
    PointsTransactionSerializer,
    PrivateFeedbackSerializer,
    RewardSerializer,
    VisitSerializer,
    get_customer_points_balance,
)


class CustomerIdentifySerializer(serializers.Serializer):
    phone_e164 = serializers.CharField(max_length=20, required=False, allow_blank=True)
    card_code = serializers.CharField(max_length=16, required=False, allow_blank=True)
    marketing_opt_in = serializers.BooleanField(required=False, default=False)
    referral_code = serializers.CharField(max_length=16, required=False, allow_blank=True)


class PublicCustomerIdentifyView(PublicVenueMixin, APIView):
    """
    POST /api/public/venues/<slug>/customers/identify/

    Identifies or registers a customer for this venue via phone (+216) and returns:
    - Points wallet balance, reward tiers, recent point transactions, personal referral code
    - Legacy stamp progress & unredeemed rewards (backwards-compatible)
    """

    def post(self, request, slug: str):
        venue = self.get_public_venue()
        ser = CustomerIdentifySerializer(data=request.data)
        ser.is_valid(raise_exception=True)

        phone = (ser.validated_data.get("phone_e164") or "").strip()
        card_code = (ser.validated_data.get("card_code") or "").strip().upper()
        ref_code = (ser.validated_data.get("referral_code") or "").strip().upper()

        if card_code:
            customer = (
                Customer.objects.for_venue(venue.id)
                .filter(referral_code=card_code)
                .first()
            )
            if customer is None and not phone:
                return Response(
                    {"detail": "Carte fidélité introuvable."},
                    status=status.HTTP_404_NOT_FOUND,
                )
            created = False
        else:
            customer = None
            created = False

        if customer is None:
            if not phone:
                raise serializers.ValidationError(
                    {"phone_e164": "Numéro de téléphone requis."}
                )
            customer, created = Customer.objects.get_or_create(
                venue=venue,
                phone_e164=phone,
                defaults={"marketing_opt_in": ser.validated_data["marketing_opt_in"]},
            )
        customer.ensure_referral_code()

        if not created and "marketing_opt_in" in request.data:
            customer.marketing_opt_in = ser.validated_data["marketing_opt_in"]
            customer.save(update_fields=["marketing_opt_in", "updated_at"])

        # Attach referrer only if new/unreferred customer and code belongs to another customer in this venue
        if ref_code and customer.referred_by_id is None:
            referrer = (
                Customer.objects.for_venue(venue.id)
                .filter(referral_code=ref_code)
                .exclude(id=customer.id)
                .first()
            )
            if referrer is not None:
                customer.referred_by = referrer
                customer.save(update_fields=["referred_by", "updated_at"])

        program = LoyaltyProgram.objects.for_venue(venue.id).first()
        confirmed_visits = (
            Visit.objects.for_venue(venue.id)
            .filter(customer=customer, status=Visit.Status.CONFIRMED)
            .count()
        )
        unredeemed_rewards = Reward.objects.for_venue(venue.id).filter(
            customer=customer,
            redeemed_at__isnull=True,
        )

        stamps_required = program.stamps_required if program else 0
        current_stamps = (
            confirmed_visits % stamps_required if stamps_required > 0 else confirmed_visits
        )

        points_balance = get_customer_points_balance(venue.id, customer.id)
        reward_tiers = LoyaltyRewardTier.objects.for_venue(venue.id).filter(is_active=True)
        recent_txs = PointsTransaction.objects.for_venue(venue.id).filter(
            customer=customer
        )[:10]

        follow_notes = list(
            PointsTransaction.objects.for_venue(venue.id)
            .filter(
                customer=customer,
                kind=PointsTransaction.Kind.FOLLOW,
                status__in=[
                    PointsTransaction.Status.PENDING,
                    PointsTransaction.Status.CONFIRMED,
                ],
            )
            .values_list("note", "status")
        )
        followed_platforms: list[str] = []
        for note_val, _st in follow_notes:
            low = (note_val or "").strip().lower()
            if low.startswith("follow "):
                plat = low.split()[1] if len(low.split()) > 1 else ""
                if plat and plat not in followed_platforms:
                    followed_platforms.append(plat)
            elif "all" not in followed_platforms:
                followed_platforms.append("all")

        follow_tx_status = follow_notes[0][1] if follow_notes else None
        review_tx = (
            PointsTransaction.objects.for_venue(venue.id)
            .filter(
                customer=customer,
                kind=PointsTransaction.Kind.GOOGLE_REVIEW,
                status__in=[
                    PointsTransaction.Status.PENDING,
                    PointsTransaction.Status.CONFIRMED,
                ],
            )
            .order_by("-created_at")
            .values("status")
            .first()
        )

        return Response(
            {
                "customer": CustomerSerializer(customer).data,
                "loyalty_program": (
                    LoyaltyProgramSerializer(program).data if program else None
                ),
                "points_balance": points_balance,
                "claimed_actions": {
                    "follow": len(follow_notes) > 0,
                    "follow_status": follow_tx_status,
                    "followed_platforms": followed_platforms,
                    "google_review": review_tx is not None,
                    "google_review_status": review_tx["status"] if review_tx else None,
                },
                "reward_tiers": LoyaltyRewardTierSerializer(reward_tiers, many=True).data,
                "recent_transactions": PointsTransactionSerializer(
                    recent_txs, many=True
                ).data,
                "confirmed_visits": confirmed_visits,
                "current_stamps": current_stamps,
                "unredeemed_rewards": RewardSerializer(unredeemed_rewards, many=True).data,
            },
            status=status.HTTP_200_OK,
        )


class PublicPointsRequestView(PublicVenueMixin, APIView):
    """
    POST /api/public/venues/<slug>/loyalty/request/

    Customer submits a PENDING points request (`visit`, `purchase`, or `redeem`).
    NEVER auto-confirms — staff must validate at the counter to prevent fraud.
    """

    def post(self, request, slug: str):
        venue = self.get_public_venue()
        phone = str(request.data.get("phone_e164") or "").strip()
        kind = str(request.data.get("kind") or "visit").strip().lower()
        reward_tier_id = request.data.get("reward_tier_id")

        if not phone:
            raise serializers.ValidationError({"phone_e164": "Numéro de téléphone requis."})
        if kind not in {"visit", "purchase", "follow", "google_review", "redeem"}:
            raise serializers.ValidationError(
                {
                    "kind": (
                        "Action non autorisée "
                        "(visit, purchase, follow, google_review ou redeem uniquement)."
                    )
                }
            )

        program = LoyaltyProgram.objects.for_venue(venue.id).first()
        if program is None and venue.business_type == Venue.BusinessType.BUSINESS:
            from apps.biolink.models import BusinessProfile

            bp = BusinessProfile.objects.for_venue(venue.id).first()
            if bp and bp.show_loyalty:
                program = LoyaltyProgram.objects.create(venue=venue, is_active=True)

        if not program or not program.is_active:
            return Response(
                {"detail": "Le programme de fidélité n'est pas actif pour cet établissement."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        customer, _ = Customer.objects.get_or_create(venue=venue, phone_e164=phone)
        customer.ensure_referral_code()

        # Phase 2 Anti-fraud: max 1 visit scan per customer per day + daily points cap
        today_start = timezone.now().replace(hour=0, minute=0, second=0, microsecond=0)
        if kind == "visit":
            already_visited_today = (
                PointsTransaction.objects.for_venue(venue.id)
                .filter(
                    customer=customer,
                    kind=PointsTransaction.Kind.VISIT,
                    status__in=[
                        PointsTransaction.Status.PENDING,
                        PointsTransaction.Status.CONFIRMED,
                    ],
                    created_at__gte=today_start,
                )
                .exists()
            )
            if already_visited_today:
                return Response(
                    {"detail": "1 seule visite par jour est autorisée pour votre carte."},
                    status=status.HTTP_429_TOO_MANY_REQUESTS,
                )

        # Anti-spam cooldown: max 1 pending visit/purchase request per 10 minutes
        cooldown_since = timezone.now() - timedelta(minutes=10)
        if kind in {"visit", "purchase"}:
            daily_requests = (
                PointsTransaction.objects.for_venue(venue.id)
                .filter(
                    customer=customer,
                    kind__in=[PointsTransaction.Kind.VISIT, PointsTransaction.Kind.PURCHASE],
                    status__in=[
                        PointsTransaction.Status.PENDING,
                        PointsTransaction.Status.CONFIRMED,
                    ],
                    created_at__gte=today_start,
                )
                .count()
            )
            if daily_requests >= 5:
                return Response(
                    {"detail": "Plafond quotidien atteint. Revenez demain !"},
                    status=status.HTTP_429_TOO_MANY_REQUESTS,
                )

            if (
                PointsTransaction.objects.for_venue(venue.id)
                .filter(
                    customer=customer,
                    kind=kind,
                    status=PointsTransaction.Status.PENDING,
                    created_at__gte=cooldown_since,
                )
                .exists()
            ):
                return Response(
                    {
                        "detail": "Vous avez déjà une demande en attente de validation au comptoir."
                    },
                    status=status.HTTP_200_OK,
                )

            delta = (
                program.points_per_purchase
                if kind == "purchase"
                else program.points_per_visit
            )
            expires_at = (
                timezone.now() + timedelta(days=program.points_expiry_days)
                if program.points_expiry_days > 0
                else None
            )
            tx = PointsTransaction.objects.create(
                venue=venue,
                customer=customer,
                delta=delta,
                kind=kind,
                status=PointsTransaction.Status.PENDING,
                expires_at=expires_at,
            )
            return Response(
                PointsTransactionSerializer(tx).data,
                status=status.HTTP_201_CREATED,
            )

        if kind in {"follow", "google_review"}:
            raw_platform = str(request.data.get("platform") or "").strip().lower()
            safe_platform = "".join(ch for ch in raw_platform if ch.isalnum() or ch in {"_", "-"})[:32]
            if kind == "follow":
                note = (
                    f"Follow {safe_platform.capitalize()} (à vérifier)"
                    if safe_platform
                    else "Follow réseau social (à vérifier)"
                )
            else:
                note = "Avis Google Maps (à vérifier)"

            with transaction.atomic():
                # Lock customer row to prevent race-condition double follow claims per platform
                Customer.objects.for_venue(venue.id).select_for_update().get(pk=customer.pk)
                dup_qs = PointsTransaction.objects.for_venue(venue.id).filter(
                    customer=customer,
                    kind=kind,
                    status__in=[
                        PointsTransaction.Status.PENDING,
                        PointsTransaction.Status.CONFIRMED,
                    ],
                )
                if kind == "follow" and safe_platform:
                    dup_qs = dup_qs.filter(note=note)

                if dup_qs.exists():
                    return Response(
                        {
                            "already_claimed": True,
                            "detail": (
                                f"Vous avez déjà suivi {safe_platform.capitalize()} sur cette carte."
                                if kind == "follow" and safe_platform
                                else (
                                    "Vous avez déjà utilisé ce bonus Follow sur cette carte."
                                    if kind == "follow"
                                    else "Bonus Avis Google déjà demandé ou validé pour cette carte."
                                )
                            ),
                        },
                        status=status.HTTP_200_OK,
                    )

                delta = (
                    program.points_per_follow
                    if kind == "follow"
                    else program.points_per_google_review
                )
                expires_at = (
                    timezone.now() + timedelta(days=program.points_expiry_days)
                    if program.points_expiry_days > 0
                    else None
                )
                tx = PointsTransaction.objects.create(
                    venue=venue,
                    customer=customer,
                    delta=delta,
                    kind=kind,
                    status=PointsTransaction.Status.PENDING,
                    note=note,
                    expires_at=expires_at,
                )
            return Response(
                PointsTransactionSerializer(tx).data,
                status=status.HTTP_201_CREATED,
            )

        # Redeem reward tier request (verified balance check, still pending staff validation)
        tier = (
            LoyaltyRewardTier.objects.for_venue(venue.id)
            .filter(id=reward_tier_id, is_active=True)
            .first()
        )
        if tier is None:
            raise serializers.ValidationError({"reward_tier_id": "Récompense introuvable."})

        balance = get_customer_points_balance(venue.id, customer.id)
        if balance < tier.points_cost:
            return Response(
                {
                    "detail": f"Solde insuffisant ({balance} pts sur {tier.points_cost} pts requis)."
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        redeem_code = secrets.token_hex(2).upper()
        tx = PointsTransaction.objects.create(
            venue=venue,
            customer=customer,
            reward_tier=tier,
            delta=-int(tier.points_cost),
            kind=PointsTransaction.Kind.REDEEM,
            status=PointsTransaction.Status.PENDING,
            note=f"[{redeem_code}] {tier.title_fr}",
        )
        payload = PointsTransactionSerializer(tx).data
        payload["redeem_code"] = redeem_code
        return Response(payload, status=status.HTTP_201_CREATED)


class PublicPrivateFeedbackView(PublicVenueMixin, APIView):
    """
    POST /api/public/venues/<slug>/feedback/

    Collects private customer survey feedback (overall/service/food 1..5 + comment).
    Optionally awards configured `points_per_survey` (max 1x per 30 days, NEVER tied to Google Maps).
    """

    def post(self, request, slug: str):
        venue = self.get_public_venue()
        phone = str(request.data.get("phone_e164") or "").strip()
        comment = str(request.data.get("comment") or "").strip()[:1000]

        def _parse_rating(val, required=False):
            if val in (None, ""):
                if required:
                    raise serializers.ValidationError({"overall_rating": "Note globale requise (1-5)."})
                return None
            try:
                num = int(val)
            except (TypeError, ValueError):
                raise serializers.ValidationError({"rating": "La note doit être entre 1 et 5."})
            if not 1 <= num <= 5:
                raise serializers.ValidationError({"rating": "La note doit être entre 1 et 5."})
            return num

        overall = _parse_rating(request.data.get("overall_rating"), required=True)
        service = _parse_rating(request.data.get("service_rating"))
        food = _parse_rating(request.data.get("food_rating"))

        customer = None
        points_awarded = 0
        if phone:
            customer, _ = Customer.objects.get_or_create(venue=venue, phone_e164=phone)
            customer.ensure_referral_code()

        fb = PrivateFeedback.objects.create(
            venue=venue,
            customer=customer,
            overall_rating=overall,
            service_rating=service,
            food_rating=food,
            comment=comment,
        )

        # Award survey points at most once every 30 days per customer
        if customer is not None:
            program = LoyaltyProgram.objects.for_venue(venue.id).first()
            if program and program.is_active and program.points_per_survey > 0:
                recent_survey = (
                    PointsTransaction.objects.for_venue(venue.id)
                    .filter(
                        customer=customer,
                        kind=PointsTransaction.Kind.SURVEY,
                        status=PointsTransaction.Status.CONFIRMED,
                        created_at__gte=timezone.now() - timedelta(days=30),
                    )
                    .exists()
                )
                if not recent_survey:
                    expires_at = (
                        timezone.now() + timedelta(days=program.points_expiry_days)
                        if program.points_expiry_days > 0
                        else None
                    )
                    PointsTransaction.objects.create(
                        venue=venue,
                        customer=customer,
                        delta=program.points_per_survey,
                        kind=PointsTransaction.Kind.SURVEY,
                        status=PointsTransaction.Status.CONFIRMED,
                        note="Sondage satisfaction privé",
                        expires_at=expires_at,
                    )
                    points_awarded = program.points_per_survey

        return Response(
            {
                "feedback": PrivateFeedbackSerializer(fb).data,
                "points_awarded": points_awarded,
            },
            status=status.HTTP_201_CREATED,
        )


class PublicVisitRequestView(PublicVenueMixin, APIView):
    """
    POST /api/public/venues/<slug>/visits/request/

    Customer requests a loyalty stamp. Always created as `pending` — only
    verified venue staff/owners can confirm it. Prevents duplicate pending
    visit spam within a 10-minute cooldown window.
    """

    def post(self, request, slug: str):
        venue = self.get_public_venue()
        phone_e164 = request.data.get("phone_e164")
        if not phone_e164:
            raise serializers.ValidationError({"phone_e164": "phone_e164 is required."})

        customer, _ = Customer.objects.get_or_create(
            venue=venue,
            phone_e164=phone_e164,
        )

        cooldown_since = timezone.now() - timedelta(minutes=10)
        existing_pending = (
            Visit.objects.for_venue(venue.id)
            .filter(
                customer=customer,
                status=Visit.Status.PENDING,
                created_at__gte=cooldown_since,
            )
            .first()
        )
        if existing_pending is not None:
            return Response(
                {
                    "detail": "You already have a pending stamp request awaiting staff confirmation.",
                    "visit": VisitSerializer(existing_pending).data,
                },
                status=status.HTTP_200_OK,
            )

        tag_id = request.data.get("tag_id")
        tag = None
        if tag_id:
            tag = Tag.objects.for_venue(venue.id).filter(id=tag_id).first()
            if tag is None:
                raise serializers.ValidationError({"tag_id": "Invalid tag for this venue."})

        visit = Visit.objects.create(
            venue=venue,
            customer=customer,
            tag=tag,
            status=Visit.Status.PENDING,
        )
        return Response(VisitSerializer(visit).data, status=status.HTTP_201_CREATED)


class PublicItemRatingView(PublicVenueMixin, APIView):
    """
    POST /api/public/venues/<slug>/ratings/

    Customer submits or updates a 1..5 rating for an item belonging to this venue.
    """

    def post(self, request, slug: str):
        venue = self.get_public_venue()
        phone_e164 = request.data.get("phone_e164")
        item_id = request.data.get("item_id")
        rating = request.data.get("rating")

        if not phone_e164:
            raise serializers.ValidationError({"phone_e164": "phone_e164 is required."})
        try:
            rating_int = int(rating)
        except (TypeError, ValueError):
            raise serializers.ValidationError({"rating": "rating must be an integer 1..5."})
        if not 1 <= rating_int <= 5:
            raise serializers.ValidationError({"rating": "rating must be between 1 and 5."})

        item = Item.objects.for_venue(venue.id).filter(id=item_id).first()
        if item is None:
            raise serializers.ValidationError({"item_id": "Item not found for this venue."})

        customer, _ = Customer.objects.get_or_create(
            venue=venue,
            phone_e164=phone_e164,
        )
        obj, created = ItemRating.objects.update_or_create(
            venue=venue,
            item=item,
            customer=customer,
            defaults={"rating": rating_int},
        )
        return Response(
            ItemRatingSerializer(obj).data,
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )


class PublicRatingsSummaryView(PublicVenueMixin, APIView):
    """
    GET /api/public/venues/<slug>/ratings/summary/

    Returns aggregated average rating and count per item for the venue's public menu.
    """

    def get(self, request, slug: str):
        venue = self.get_public_venue()
        summary = list(
            ItemRating.objects.for_venue(venue.id)
            .values("item_id")
            .annotate(avg_rating=Avg("rating"), rating_count=Count("id"))
        )
        return Response({"venue_slug": venue.slug, "items": summary})
