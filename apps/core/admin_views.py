"""Platform Admin API views for Overview, Plans, SiteThemes, Venues, Users, and Audit Feed."""

from datetime import timedelta

from django.db import transaction
from django.db.models import Count, Sum
from django.db.models.functions import TruncDate
from django.utils import timezone
from rest_framework import mixins, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Plan, SiteTheme, TeamAuditLog, User, Venue, VenueMember
from .permissions import IsPlatformAdmin
from .serializers import PlanSerializer, SiteThemeSerializer, VenueSerializer
from .tenancy import platform_admin_db_context


class PlatformAdminMixin:
    """Restricts access to Platform Admins and runs inside `platform_admin_db_context()`."""

    permission_classes = [IsPlatformAdmin]

    def dispatch(self, request, *args, **kwargs):
        with platform_admin_db_context():
            return super().dispatch(request, *args, **kwargs)


class AdminPlanViewSet(PlatformAdminMixin, viewsets.ModelViewSet):
    queryset = Plan.objects.all().order_by("price_monthly")
    serializer_class = PlanSerializer


class AdminSiteThemeViewSet(PlatformAdminMixin, viewsets.ModelViewSet):
    queryset = SiteTheme.objects.all().order_by("code")
    serializer_class = SiteThemeSerializer


class AdminVenueDetailSerializer(VenueSerializer):
    owner_email = serializers.SerializerMethodField()
    owner_phone = serializers.SerializerMethodField()
    plan_name = serializers.CharField(source="plan.name", read_only=True)
    scans_count = serializers.SerializerMethodField()
    customers_count = serializers.SerializerMethodField()
    subscription_status = serializers.SerializerMethodField()
    trial_end = serializers.SerializerMethodField()
    trial_days_left = serializers.SerializerMethodField()
    loyalty_active = serializers.SerializerMethodField()

    class Meta(VenueSerializer.Meta):
        fields = [
            *VenueSerializer.Meta.fields,
            "plan_name",
            "owner_email",
            "owner_phone",
            "scans_count",
            "customers_count",
            "subscription_status",
            "trial_end",
            "trial_days_left",
            "loyalty_active",
        ]

    def _get_owner(self, obj: Venue):
        owner_member = (
            VenueMember.objects.filter(venue=obj, role=VenueMember.Role.OWNER)
            .select_related("user")
            .order_by("created_at")
            .first()
        )
        return owner_member.user if owner_member else None

    def get_owner_email(self, obj: Venue) -> str:
        owner = self._get_owner(obj)
        return owner.email if owner and owner.email else ""

    def get_owner_phone(self, obj: Venue) -> str:
        owner = self._get_owner(obj)
        return owner.phone_e164 if owner else ""

    def get_scans_count(self, obj: Venue) -> int:
        from apps.biolink.models import ProfileEvent
        from apps.tracking.models import Scan

        return (
            Scan.objects.filter(venue=obj).count()
            + ProfileEvent.objects.filter(
                venue=obj, kind=ProfileEvent.Kind.PAGE_VIEW
            ).count()
        )

    def get_customers_count(self, obj: Venue) -> int:
        from apps.loyalty.models import Customer

        return Customer.objects.filter(venue=obj).count()

    def _get_latest_sub(self, obj: Venue):
        from apps.billing.models import Subscription

        return (
            Subscription.objects.filter(venue=obj)
            .order_by("-created_at")
            .first()
        )

    def get_subscription_status(self, obj: Venue) -> str | None:
        sub = self._get_latest_sub(obj)
        return sub.status if sub else None

    def get_trial_end(self, obj: Venue) -> str | None:
        sub = self._get_latest_sub(obj)
        if sub and sub.status == "trial" and sub.current_period_end:
            return sub.current_period_end.isoformat()
        return None

    def get_trial_days_left(self, obj: Venue) -> int | None:
        sub = self._get_latest_sub(obj)
        if sub and sub.status == "trial" and sub.current_period_end:
            delta = (sub.current_period_end - timezone.localdate()).days
            return max(0, delta)
        return None

    def get_loyalty_active(self, obj: Venue) -> bool:
        from apps.loyalty.models import LoyaltyProgram

        prog = LoyaltyProgram.objects.filter(venue=obj).first()
        return bool(prog and prog.is_active)


class AdminVenueViewSet(PlatformAdminMixin, viewsets.ModelViewSet):
    queryset = Venue.objects.select_related("theme", "plan").order_by("-created_at")
    serializer_class = AdminVenueDetailSerializer

    @action(detail=True, methods=["post"])
    def suspend(self, request, pk=None):
        venue = self.get_object()
        venue.status = Venue.Status.SUSPENDED
        venue.save(update_fields=["status", "updated_at"])
        return Response(
            AdminVenueDetailSerializer(venue).data, status=status.HTTP_200_OK
        )

    @action(detail=True, methods=["post"])
    def activate(self, request, pk=None):
        venue = self.get_object()
        venue.status = Venue.Status.ACTIVE
        venue.save(update_fields=["status", "updated_at"])
        return Response(
            AdminVenueDetailSerializer(venue).data, status=status.HTTP_200_OK
        )

    @action(detail=True, methods=["post"], url_path="activate-loyalty-trial")
    def activate_loyalty_trial(self, request, pk=None):
        """Activate venue + 30-day free trial subscription + Loyalty feature."""
        from apps.billing.models import Subscription
        from apps.biolink.models import BusinessProfile
        from apps.biolink.views import invalidate_public_profile_cache
        from apps.loyalty.models import LoyaltyProgram

        venue = self.get_object()
        end_date = timezone.localdate() + timedelta(days=30)

        with transaction.atomic():
            if venue.status != Venue.Status.ACTIVE:
                venue.status = Venue.Status.ACTIVE
                venue.save(update_fields=["status", "updated_at"])

            sub = (
                Subscription.objects.filter(venue=venue)
                .order_by("-created_at")
                .first()
            )
            if sub is None:
                Subscription.objects.create(
                    venue=venue,
                    plan=venue.plan,
                    status=Subscription.Status.TRIAL,
                    current_period_end=end_date,
                )
            else:
                sub.plan = venue.plan
                sub.status = Subscription.Status.TRIAL
                sub.current_period_end = end_date
                sub.save(
                    update_fields=["plan", "status", "current_period_end", "updated_at"]
                )

            prog, created = LoyaltyProgram.objects.get_or_create(
                venue=venue,
                defaults={"is_active": True},
            )
            if not created and not prog.is_active:
                prog.is_active = True
                prog.save(update_fields=["is_active", "updated_at"])

            if venue.business_type == Venue.BusinessType.BUSINESS:
                bp = BusinessProfile.objects.filter(venue=venue).first()
                if bp and not bp.show_loyalty:
                    bp.show_loyalty = True
                    bp.save(update_fields=["show_loyalty", "updated_at"])
                invalidate_public_profile_cache(venue.slug)

        return Response(
            {
                "detail": "Essai 30 jours Fidélité activé avec succès.",
                "trial_end": end_date.isoformat(),
                "venue": AdminVenueDetailSerializer(venue).data,
            },
            status=status.HTTP_200_OK,
        )


class AdminUserSerializer(serializers.ModelSerializer):
    venues = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            "id",
            "email",
            "phone_e164",
            "is_active",
            "is_platform_admin",
            "created_at",
            "venues",
        ]
        read_only_fields = ["id", "email", "phone_e164", "is_platform_admin", "created_at"]

    def get_venues(self, obj: User) -> list[dict]:
        return [
            {
                "venue_id": str(m.venue_id),
                "venue_name": m.venue.name,
                "venue_slug": m.venue.slug,
                "business_type": m.venue.business_type,
                "role": m.role,
            }
            for m in VenueMember.objects.filter(user=obj).select_related("venue")
        ]


class AdminUserViewSet(
    PlatformAdminMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    queryset = User.objects.all().order_by("-created_at")
    serializer_class = AdminUserSerializer

    def partial_update(self, request, *args, **kwargs):
        target = self.get_object()
        if target.id == request.user.id and request.data.get("is_active") is False:
            return Response(
                {"detail": "Vous ne pouvez pas désactiver votre propre compte."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return super().partial_update(request, *args, **kwargs)


class AdminOverviewView(PlatformAdminMixin, APIView):
    """GET /api/admin/overview/ — Platform-wide KPIs, alerts, and 14-day series."""

    def get(self, request):
        from apps.billing.models import Invoice, Payment, Subscription
        from apps.biolink.models import ProfileEvent
        from apps.loyalty.models import Customer
        from apps.orders.models import Order
        from apps.tracking.models import Scan

        now = timezone.now()
        today = timezone.localdate()
        today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        month_start = today_start.replace(day=1)
        since_30 = now - timedelta(days=30)

        venues_qs = Venue.objects.all()
        venues_total = venues_qs.count()
        venues_active = venues_qs.filter(status=Venue.Status.ACTIVE).count()
        venues_pending = venues_qs.filter(status=Venue.Status.PENDING).count()
        venues_suspended = venues_qs.filter(status=Venue.Status.SUSPENDED).count()
        restaurants_count = venues_qs.filter(
            business_type=Venue.BusinessType.RESTAURANT
        ).count()
        businesses_count = venues_qs.filter(
            business_type=Venue.BusinessType.BUSINESS
        ).count()

        users_total = User.objects.count()
        users_active = User.objects.filter(is_active=True).count()
        customers_total = Customer.objects.count()

        scans_30d = (
            Scan.objects.filter(scanned_at__gte=since_30).count()
            + ProfileEvent.objects.filter(
                kind=ProfileEvent.Kind.PAGE_VIEW, created_at__gte=since_30
            )
            .exclude(source__in=["qr", "nfc"])
            .count()
        )
        scans_today = (
            Scan.objects.filter(scanned_at__gte=today_start).count()
            + ProfileEvent.objects.filter(
                kind=ProfileEvent.Kind.PAGE_VIEW, created_at__gte=today_start
            )
            .exclude(source__in=["qr", "nfc"])
            .count()
        )
        orders_30d = Order.objects.filter(created_at__gte=since_30).count()

        revenue_month_dt = float(
            Payment.objects.filter(created_at__gte=month_start).aggregate(
                t=Sum("amount")
            )["t"]
            or 0
        )
        revenue_total_dt = float(
            Payment.objects.aggregate(t=Sum("amount"))["t"] or 0
        )
        active_subscriptions = Subscription.objects.filter(
            status=Subscription.Status.ACTIVE
        ).count()
        trial_subscriptions = Subscription.objects.filter(
            status=Subscription.Status.TRIAL
        ).count()
        unpaid_qs = Invoice.objects.filter(status=Invoice.Status.UNPAID)
        unpaid_invoices_count = unpaid_qs.count()
        unpaid_invoices_amount = float(
            unpaid_qs.aggregate(t=Sum("amount"))["t"] or 0
        )

        # Alerts
        pending_venues = [
            {
                "id": str(v.id),
                "name": v.name,
                "slug": v.slug,
                "business_type": v.business_type,
                "created_at": v.created_at.isoformat(),
            }
            for v in venues_qs.filter(status=Venue.Status.PENDING).order_by(
                "-created_at"
            )[:10]
        ]
        unpaid_invoices = [
            {
                "id": str(inv.id),
                "invoice_no": inv.invoice_no,
                "venue_id": str(inv.venue_id),
                "venue_name": inv.venue.name,
                "amount": float(inv.amount),
                "created_at": inv.created_at.isoformat(),
            }
            for inv in unpaid_qs.select_related("venue").order_by("-created_at")[:10]
        ]
        expiring_trials = [
            {
                "id": str(sub.id),
                "venue_id": str(sub.venue_id),
                "venue_name": sub.venue.name,
                "current_period_end": sub.current_period_end.isoformat(),
            }
            for sub in Subscription.objects.filter(
                status=Subscription.Status.TRIAL,
                current_period_end__lte=today + timedelta(days=7),
            )
            .select_related("venue")
            .order_by("current_period_end")[:10]
        ]

        # 14-day series
        chart_days = 14
        chart_start = (now - timedelta(days=chart_days - 1)).replace(
            hour=0, minute=0, second=0, microsecond=0
        )
        venues_by_day = {
            row["d"].strftime("%Y-%m-%d"): row["c"]
            for row in Venue.objects.filter(created_at__gte=chart_start)
            .annotate(d=TruncDate("created_at"))
            .values("d")
            .annotate(c=Count("id"))
        }
        scans_by_day = {
            row["d"].strftime("%Y-%m-%d"): row["c"]
            for row in Scan.objects.filter(scanned_at__gte=chart_start)
            .annotate(d=TruncDate("scanned_at"))
            .values("d")
            .annotate(c=Count("id"))
        }
        bio_by_day = {
            row["d"].strftime("%Y-%m-%d"): row["c"]
            for row in ProfileEvent.objects.filter(
                kind=ProfileEvent.Kind.PAGE_VIEW, created_at__gte=chart_start
            )
            .exclude(source__in=["qr", "nfc"])
            .annotate(d=TruncDate("created_at"))
            .values("d")
            .annotate(c=Count("id"))
        }
        payments_by_day = {
            row["d"].strftime("%Y-%m-%d"): float(row["t"] or 0)
            for row in Payment.objects.filter(created_at__gte=chart_start)
            .annotate(d=TruncDate("created_at"))
            .values("d")
            .annotate(t=Sum("amount"))
        }

        daily_series = []
        for offset in range(chart_days):
            d = chart_start + timedelta(days=offset)
            key = d.strftime("%Y-%m-%d")
            daily_series.append(
                {
                    "date": key,
                    "label": d.strftime("%d/%m"),
                    "new_venues": venues_by_day.get(key, 0),
                    "scans": scans_by_day.get(key, 0) + bio_by_day.get(key, 0),
                    "payments_dt": payments_by_day.get(key, 0.0),
                }
            )

        return Response(
            {
                "kpis": {
                    "venues_total": venues_total,
                    "venues_active": venues_active,
                    "venues_pending": venues_pending,
                    "venues_suspended": venues_suspended,
                    "restaurants_count": restaurants_count,
                    "businesses_count": businesses_count,
                    "users_total": users_total,
                    "users_active": users_active,
                    "customers_total": customers_total,
                    "scans_30d": scans_30d,
                    "scans_today": scans_today,
                    "orders_30d": orders_30d,
                    "revenue_month_dt": revenue_month_dt,
                    "revenue_total_dt": revenue_total_dt,
                    "active_subscriptions": active_subscriptions,
                    "trial_subscriptions": trial_subscriptions,
                    "unpaid_invoices_count": unpaid_invoices_count,
                    "unpaid_invoices_amount": unpaid_invoices_amount,
                },
                "alerts": {
                    "pending_venues": pending_venues,
                    "unpaid_invoices": unpaid_invoices,
                    "expiring_trials": expiring_trials,
                },
                "daily_series": daily_series,
            }
        )


class AdminAuditFeedView(PlatformAdminMixin, APIView):
    """GET /api/admin/audit-logs/ — Chronological platform activity & billing audit feed."""

    def get(self, request):
        from apps.billing.models import Payment, Subscription

        items: list[dict] = []

        for p in Payment.objects.select_related("venue", "invoice", "received_by").order_by(
            "-created_at"
        )[:20]:
            items.append(
                {
                    "id": f"pay-{p.id}",
                    "type": "payment",
                    "title": f"Paiement cash reçu ({p.amount} TND)",
                    "subtitle": f"{p.venue.name} · Reçu {p.receipt_no} · Facture {p.invoice.invoice_no}",
                    "actor": (p.received_by.email or p.received_by.phone_e164)
                    if p.received_by
                    else "Admin",
                    "created_at": p.created_at.isoformat(),
                }
            )

        for s in Subscription.objects.select_related("venue", "plan").order_by(
            "-updated_at"
        )[:20]:
            items.append(
                {
                    "id": f"sub-{s.id}",
                    "type": "subscription",
                    "title": f"Abonnement {s.status} ({s.plan.name})",
                    "subtitle": f"{s.venue.name} · Échéance {s.current_period_end.isoformat()}",
                    "actor": "Plateforme",
                    "created_at": s.updated_at.isoformat(),
                }
            )

        for v in Venue.objects.order_by("-created_at")[:15]:
            items.append(
                {
                    "id": f"venue-{v.id}",
                    "type": "venue",
                    "title": f"Établissement créé ({v.business_type})",
                    "subtitle": f"{v.name} (/{v.slug}) · Statut : {v.status}",
                    "actor": "Inscription",
                    "created_at": v.created_at.isoformat(),
                }
            )

        for log in TeamAuditLog.objects.select_related("venue", "actor").order_by(
            "-created_at"
        )[:15]:
            items.append(
                {
                    "id": f"team-{log.id}",
                    "type": "team",
                    "title": f"Équipe : {log.get_action_display()}",
                    "subtitle": f"{log.venue.name} · {log.target_phone}",
                    "actor": (log.actor.email or log.actor.phone_e164)
                    if log.actor
                    else "Système",
                    "created_at": log.created_at.isoformat(),
                }
            )

        items.sort(key=lambda x: x["created_at"], reverse=True)
        return Response({"results": items[:40]})
