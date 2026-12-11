from datetime import timedelta

from django.core.cache import cache
from django.db import transaction
from django.utils import timezone
from rest_framework import generics, mixins, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.permissions import IsVenueMember, IsVenueOwner
from apps.core.views import TenantContextMixin

from .wizard import compute_loyalty_wizard_plan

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


class CustomerViewSet(
    TenantContextMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    viewsets.GenericViewSet,
):
    queryset = Customer.objects.order_by("-last_visit_at", "-created_at")
    serializer_class = CustomerSerializer
    permission_classes = [IsVenueMember]


class LoyaltyProgramView(TenantContextMixin, generics.RetrieveUpdateAPIView):
    serializer_class = LoyaltyProgramSerializer

    def get_permissions(self):
        if self.request.method in ("PUT", "PATCH"):
            return [IsVenueOwner()]
        return [IsVenueMember()]

    def get_object(self):
        obj, _ = LoyaltyProgram.objects.get_or_create(
            venue=self.venue,
            defaults={
                "is_active": True,
                "mode": LoyaltyProgram.Mode.POINTS,
                "stamps_required": 10,
                "reward_text": "1 café offert",
                "points_per_visit": 5,
                "points_per_purchase": 20,
                "points_per_referral": 30,
                "points_per_survey": 5,
                "points_per_event": 10,
                "points_expiry_days": 180,
            },
        )
        return obj

    def perform_update(self, serializer):
        serializer.save()
        from apps.biolink.views import invalidate_public_profile_cache

        invalidate_public_profile_cache(self.venue.slug)


class LoyaltyWizardSuggestSerializer(serializers.Serializer):
    niche = serializers.CharField(max_length=32, default="general")
    average_ticket_dt = serializers.FloatField(min_value=2.0, max_value=5000.0, default=25.0)
    budget_pct = serializers.IntegerField(min_value=3, max_value=15, default=7)
    mode = serializers.ChoiceField(choices=["points", "stamps"], default="points")


class LoyaltyWizardSuggestView(TenantContextMixin, APIView):
    """
    POST /api/venues/<venue_id>/loyalty/wizard-suggest/
    Server-side AI + deterministic budget calculator for the Loyalty Wizard.
    Rate-limited per venue to avoid AI abuse.
    """

    permission_classes = [IsVenueOwner]

    def post(self, request, venue_id=None):
        rate_key = f"loyalty:wizard:rl:{self.venue_id}"
        hits = cache.get(rate_key, 0)
        if hits >= 15:
            return Response(
                {"detail": "Trop de générations récentes. Patientez quelques minutes."},
                status=status.HTTP_429_TOO_MANY_REQUESTS,
            )
        cache.set(rate_key, hits + 1, timeout=3600)

        ser = LoyaltyWizardSuggestSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        plan = compute_loyalty_wizard_plan(**ser.validated_data)
        return Response(plan, status=status.HTTP_200_OK)


class LoyaltyRewardTierViewSet(TenantContextMixin, viewsets.ModelViewSet):
    """Owner CRUD for multi-tier point rewards (e.g. 200 pts Café offert, 350 pts Dessert)."""

    queryset = LoyaltyRewardTier.objects.order_by("points_cost", "sort_order", "created_at")
    serializer_class = LoyaltyRewardTierSerializer

    def get_permissions(self):
        if self.action in ("list", "retrieve"):
            return [IsVenueMember()]
        return [IsVenueOwner()]

    def _clear_biolink_cache(self):
        from apps.biolink.views import invalidate_public_profile_cache

        invalidate_public_profile_cache(self.venue.slug)

    def perform_create(self, serializer):
        serializer.save(venue=self.venue)
        self._clear_biolink_cache()

    def perform_update(self, serializer):
        serializer.save()
        self._clear_biolink_cache()

    def perform_destroy(self, instance):
        super().perform_destroy(instance)
        self._clear_biolink_cache()


class PointsTransactionViewSet(
    TenantContextMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    viewsets.GenericViewSet,
):
    """
    Staff & Owner counter validation for pending points requests & redemptions,
    plus 1-click quick award at the cashier by customer phone (+216).
    """

    permission_classes = [IsVenueMember]
    queryset = PointsTransaction.objects.select_related(
        "customer", "reward_tier", "confirmed_by"
    ).order_by("-created_at")
    serializer_class = PointsTransactionSerializer

    def get_queryset(self):
        qs = super().get_queryset()
        status_filter = self.request.query_params.get("status")
        if status_filter in PointsTransaction.Status.values:
            qs = qs.filter(status=status_filter)
        return qs

    def _credit_referrer_if_first_action(self, customer: Customer, program: LoyaltyProgram | None):
        """Award referral bonus ONCE when a referred customer completes their first confirmed action."""
        if not customer.referred_by_id or not program or program.points_per_referral <= 0:
            return False
        already_paid = (
            PointsTransaction.objects.for_venue(self.venue_id)
            .filter(
                customer_id=customer.referred_by_id,
                kind=PointsTransaction.Kind.REFERRAL,
                note__contains=str(customer.id),
            )
            .exists()
        )
        if already_paid:
            return False
        expires_at = (
            timezone.now() + timedelta(days=program.points_expiry_days)
            if program.points_expiry_days > 0
            else None
        )
        PointsTransaction.objects.create(
            venue=self.venue,
            customer_id=customer.referred_by_id,
            delta=program.points_per_referral,
            kind=PointsTransaction.Kind.REFERRAL,
            status=PointsTransaction.Status.CONFIRMED,
            note=f"Parrainage validé ({customer.phone_e164} · {customer.id})",
            expires_at=expires_at,
        )
        return True

    @action(detail=True, methods=["post"])
    def confirm(self, request, venue_id=None, pk=None):
        with transaction.atomic():
            tx = self.get_queryset().select_for_update(of=("self",)).get(pk=pk)
            if tx.status != PointsTransaction.Status.PENDING:
                return Response(
                    {"detail": f"Transaction déjà {tx.status}."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            if tx.kind == PointsTransaction.Kind.REDEEM:
                balance = get_customer_points_balance(self.venue_id, tx.customer_id)
                if balance + tx.delta < 0:
                    return Response(
                        {"detail": "Solde insuffisant pour valider cet échange."},
                        status=status.HTTP_400_BAD_REQUEST,
                    )

            now = timezone.now()
            tx.status = PointsTransaction.Status.CONFIRMED
            tx.confirmed_by = request.user
            tx.save(update_fields=["status", "confirmed_by", "updated_at"])

            referral_credited = False
            if tx.kind in (PointsTransaction.Kind.VISIT, PointsTransaction.Kind.PURCHASE):
                Customer.objects.for_venue(self.venue_id).filter(
                    id=tx.customer_id
                ).update(last_visit_at=now)
                program = LoyaltyProgram.objects.for_venue(self.venue_id).first()
                referral_credited = self._credit_referrer_if_first_action(
                    tx.customer, program
                )

        return Response(
            {
                "transaction": PointsTransactionSerializer(tx).data,
                "referral_credited": referral_credited,
            }
        )

    @action(detail=True, methods=["post"])
    def reject(self, request, venue_id=None, pk=None):
        tx = self.get_object()
        if tx.status != PointsTransaction.Status.PENDING:
            return Response(
                {"detail": f"Transaction déjà {tx.status}."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        tx.status = PointsTransaction.Status.REJECTED
        tx.confirmed_by = request.user
        tx.save(update_fields=["status", "confirmed_by", "updated_at"])
        return Response(PointsTransactionSerializer(tx).data)

    @action(detail=False, methods=["post"], url_path="quick-award")
    def quick_award(self, request, venue_id=None):
        """Staff/Owner 1-click counter award by customer phone (+216) or card code (TW-XXXXXX)."""
        raw_phone = str(request.data.get("phone_e164") or "").strip()
        raw_card = str(request.data.get("card_code") or "").strip().upper()
        if not raw_card and raw_phone.upper().startswith("TW-"):
            raw_card = raw_phone.upper()
            raw_phone = ""

        kind = str(request.data.get("kind") or "purchase").strip().lower()
        note = str(request.data.get("note") or "").strip()[:200]

        if not raw_phone and not raw_card:
            return Response(
                {"detail": "Numéro de téléphone ou code carte (TW-...) requis."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if kind not in {"visit", "purchase", "event"}:
            return Response(
                {"detail": "Type invalide (visit, purchase ou event)."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        program = LoyaltyProgram.objects.for_venue(self.venue_id).first()
        points_map = {
            "visit": program.points_per_visit if program else 5,
            "purchase": program.points_per_purchase if program else 20,
            "event": program.points_per_event if program else 10,
        }
        delta = points_map[kind]
        expires_at = (
            timezone.now() + timedelta(days=program.points_expiry_days)
            if program and program.points_expiry_days > 0
            else None
        )

        with transaction.atomic():
            if raw_card:
                customer = (
                    Customer.objects.for_venue(self.venue_id)
                    .filter(referral_code=raw_card)
                    .first()
                )
                if customer is None:
                    return Response(
                        {"detail": f"Carte {raw_card} introuvable."},
                        status=status.HTTP_404_NOT_FOUND,
                    )
            else:
                customer, _ = Customer.objects.get_or_create(
                    venue=self.venue, phone_e164=raw_phone
                )
            customer.ensure_referral_code()
            customer.last_visit_at = timezone.now()
            customer.save(update_fields=["last_visit_at", "updated_at"])

            tx = PointsTransaction.objects.create(
                venue=self.venue,
                customer=customer,
                delta=delta,
                kind=kind,
                status=PointsTransaction.Status.CONFIRMED,
                confirmed_by=request.user,
                note=note or "Validé au comptoir",
                expires_at=expires_at,
            )
            referral_credited = self._credit_referrer_if_first_action(customer, program)

        return Response(
            {
                "transaction": PointsTransactionSerializer(tx).data,
                "new_balance": get_customer_points_balance(self.venue_id, customer.id),
                "referral_credited": referral_credited,
            },
            status=status.HTTP_201_CREATED,
        )


class PrivateFeedbackViewSet(
    TenantContextMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    viewsets.GenericViewSet,
):
    permission_classes = [IsVenueMember]
    queryset = PrivateFeedback.objects.select_related("customer").order_by("-created_at")
    serializer_class = PrivateFeedbackSerializer


class VisitViewSet(
    TenantContextMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    viewsets.GenericViewSet,
):
    """
    Staff & Owner screen for confirming/rejecting pending loyalty visits.
    Confirming a visit updates `customer.last_visit_at` and automatically issues
    a `Reward` when confirmed visits reach `stamps_required`.
    """

    permission_classes = [IsVenueMember]
    queryset = Visit.objects.select_related("customer", "tag", "confirmed_by").order_by(
        "-created_at"
    )
    serializer_class = VisitSerializer

    def get_queryset(self):
        qs = super().get_queryset()
        status_filter = self.request.query_params.get("status")
        if status_filter in Visit.Status.values:
            qs = qs.filter(status=status_filter)
        return qs

    @action(detail=True, methods=["post"])
    def confirm(self, request, venue_id=None, pk=None):
        with transaction.atomic():
            visit = self.get_queryset().select_for_update(of=("self",)).get(pk=pk)
            if visit.status != Visit.Status.PENDING:
                return Response(
                    {"detail": f"Visit is already {visit.status}."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            now = timezone.now()
            visit.status = Visit.Status.CONFIRMED
            visit.confirmed_by = request.user
            visit.save(update_fields=["status", "confirmed_by", "updated_at"])

            Customer.objects.for_venue(self.venue_id).filter(
                id=visit.customer_id
            ).update(last_visit_at=now)

            reward_issued = None
            program = LoyaltyProgram.objects.for_venue(self.venue_id).first()
            if program and program.stamps_required > 0:
                confirmed_count = (
                    Visit.objects.for_venue(self.venue_id)
                    .filter(
                        customer_id=visit.customer_id,
                        status=Visit.Status.CONFIRMED,
                    )
                    .count()
                )
                if confirmed_count % program.stamps_required == 0:
                    reward = Reward.objects.create(
                        venue=self.venue,
                        customer_id=visit.customer_id,
                    )
                    reward_issued = RewardSerializer(reward).data

        return Response(
            {
                "visit": VisitSerializer(visit).data,
                "reward_issued": reward_issued,
            }
        )

    @action(detail=True, methods=["post"])
    def reject(self, request, venue_id=None, pk=None):
        visit = self.get_object()
        if visit.status != Visit.Status.PENDING:
            return Response(
                {"detail": f"Visit is already {visit.status}."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        visit.status = Visit.Status.REJECTED
        visit.confirmed_by = request.user
        visit.save(update_fields=["status", "confirmed_by", "updated_at"])
        return Response(VisitSerializer(visit).data)


class RewardViewSet(
    TenantContextMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    viewsets.GenericViewSet,
):
    permission_classes = [IsVenueMember]
    queryset = Reward.objects.select_related("customer", "redeemed_by").order_by(
        "-created_at"
    )
    serializer_class = RewardSerializer

    @action(detail=True, methods=["post"])
    def redeem(self, request, venue_id=None, pk=None):
        with transaction.atomic():
            reward = self.get_queryset().select_for_update(of=("self",)).get(pk=pk)
            if reward.redeemed_at is not None:
                return Response(
                    {"detail": "Reward has already been redeemed."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            reward.redeemed_at = timezone.now()
            reward.redeemed_by = request.user
            reward.save(update_fields=["redeemed_at", "redeemed_by", "updated_at"])
        return Response(RewardSerializer(reward).data)


class ItemRatingViewSet(
    TenantContextMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    viewsets.GenericViewSet,
):
    permission_classes = [IsVenueMember]
    queryset = ItemRating.objects.select_related("item", "customer").order_by(
        "-created_at"
    )
    serializer_class = ItemRatingSerializer
