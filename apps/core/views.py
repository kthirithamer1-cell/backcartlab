"""Core multi-tenant view mixins, health check, and venue/member APIs."""

from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework import generics, mixins, serializers as drf_serializers, status, viewsets
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Plan, SiteTheme, Venue, VenueMember
from .permissions import IsVenueMember, IsVenueOwner
from .serializers import (
    PlanSerializer,
    PublicVenueSerializer,
    SiteThemeSerializer,
    VenueMemberSerializer,
    VenueSerializer,
)
from .tenancy import tenant_db_context, validate_venue_slug


class TenantContextMixin:
    """
    Base mixin for ALL `/api/venues/<venue_id>/...` views.

    Guarantees:
    1. Wraps the entire request handler in `tenant_db_context(venue_id)` so
       PostgreSQL RLS (`app.current_venue_id`) is active for every query.
    2. Scopes `get_queryset()` with `.for_venue(venue_id)`.
    3. Injects verified `venue` on `perform_create()` — never trusting client `venue_id`.
    4. Passes `venue` and `venue_id` into serializer context.
    """

    permission_classes = [IsVenueMember]

    @property
    def venue_id(self):
        return self.kwargs["venue_id"]

    @property
    def venue(self) -> Venue:
        venue = getattr(self.request, "venue", None)
        if venue is None:
            venue = get_object_or_404(Venue, id=self.venue_id)
            self.request.venue = venue
        return venue

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)

    def dispatch(self, request, *args, **kwargs):
        venue_id = kwargs.get("venue_id")
        if venue_id:
            with tenant_db_context(venue_id):
                response = super().dispatch(request, *args, **kwargs)
            if (
                request.method in ("POST", "PUT", "PATCH", "DELETE")
                and getattr(response, "status_code", 500) < 400
            ):
                from apps.core.bundle_views import invalidate_public_venue_cache

                venue_obj = getattr(request, "venue", None)
                slug = getattr(venue_obj, "slug", None)
                if not slug:
                    slug = (
                        Venue.objects.filter(id=venue_id)
                        .values_list("slug", flat=True)
                        .first()
                    )
                invalidate_public_venue_cache(slug)
            return response
        return super().dispatch(request, *args, **kwargs)

    def get_queryset(self):
        qs = super().get_queryset()
        return qs.for_venue(self.venue_id)

    def get_serializer_context(self):
        ctx = super().get_serializer_context()
        ctx["venue_id"] = self.venue_id
        if hasattr(self.request, "venue"):
            ctx["venue"] = self.request.venue
        return ctx

    def perform_create(self, serializer):
        serializer.save(venue=self.venue)


class PublicVenueMixin:
    """
    Base mixin for ALL `/api/public/venues/<slug>/...` views.

    Resolves an active `Venue` from `<slug>` and executes inside
    `tenant_db_context(venue.id)` so even public reads/writes are RLS-isolated.
    """

    permission_classes = [AllowAny]
    authentication_classes: list = []

    def get_public_venue(self) -> Venue:
        if not hasattr(self, "_public_venue"):
            self._public_venue = get_object_or_404(
                Venue.objects.select_related("theme", "plan", "wifi", "loyalty_program"),
                slug=self.kwargs["slug"],
                status=Venue.Status.ACTIVE,
            )
        return self._public_venue

    def dispatch(self, request, *args, **kwargs):
        slug = kwargs.get("slug")
        if slug:
            venue = Venue.objects.select_related(
                "theme", "plan", "wifi", "loyalty_program"
            ).filter(
                slug=slug,
                status=Venue.Status.ACTIVE,
            ).first()
            if venue is not None:
                self._public_venue = venue
                with tenant_db_context(venue.id):
                    return super().dispatch(request, *args, **kwargs)
        return super().dispatch(request, *args, **kwargs)


class HealthCheckView(APIView):
    permission_classes = [AllowAny]
    authentication_classes: list = []

    def get(self, request):
        return Response({"status": "ok"}, status=status.HTTP_200_OK)


class PublicPlanListView(generics.ListAPIView):
    permission_classes = [AllowAny]
    authentication_classes: list = []
    queryset = Plan.objects.all().order_by("price_monthly")
    serializer_class = PlanSerializer
    pagination_class = None


class PublicThemeListView(generics.ListAPIView):
    permission_classes = [AllowAny]
    authentication_classes: list = []
    queryset = SiteTheme.objects.all().order_by("code")
    serializer_class = SiteThemeSerializer
    pagination_class = None


class PublicVenueDetailView(PublicVenueMixin, APIView):
    """GET /api/public/venues/<slug>/"""

    def dispatch(self, request, *args, **kwargs):
        slug = kwargs.get("slug")
        if request.method == "GET" and slug:
            from django.core.cache import cache
            from django.http import JsonResponse

            cached = cache.get(f"public:venue:{slug}")
            if cached is not None:
                return JsonResponse(cached)
        return super().dispatch(request, *args, **kwargs)

    def get(self, request, slug: str):
        from django.core.cache import cache

        cache_key = f"public:venue:{slug}"
        venue = self.get_public_venue()
        data = PublicVenueSerializer(venue).data
        cache.set(cache_key, data, timeout=300)
        return Response(data)


class CreateMyVenueSerializer(drf_serializers.Serializer):
    name = drf_serializers.CharField(max_length=160)
    slug = drf_serializers.SlugField(max_length=50, validators=[validate_venue_slug])
    business_type = drf_serializers.ChoiceField(
        choices=Venue.BusinessType.choices,
        required=False,
        default=Venue.BusinessType.RESTAURANT,
    )
    default_lang = drf_serializers.CharField(max_length=10, required=False, default="ar")

    def validate_slug(self, value: str) -> str:
        if Venue.objects.filter(slug=value).exists():
            raise drf_serializers.ValidationError(
                "This venue subdomain slug is already taken."
            )
        return value


class MyVenuesListView(generics.ListCreateAPIView):
    """
    GET /api/me/venues/ — returns venues where the authenticated user is a member.
    POST /api/me/venues/ — creates a new venue and attaches the user as `owner`.
    """

    permission_classes = [IsAuthenticated]
    serializer_class = VenueSerializer

    def get_queryset(self):
        user = self.request.user
        if getattr(user, "is_platform_admin", False):
            return Venue.objects.select_related("theme", "plan").order_by("name")
        return (
            Venue.objects.filter(members__user=user)
            .select_related("theme", "plan")
            .distinct()
            .order_by("name")
        )

    def create(self, request, *args, **kwargs):
        ser = CreateMyVenueSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        data = ser.validated_data

        default_plan, _ = Plan.objects.get_or_create(
            code="starter",
            defaults={"name": "Starter", "price_monthly": 149, "max_venues": 1},
        )
        default_theme, _ = SiteTheme.objects.get_or_create(
            code="theme_1",
            defaults={
                "name": "Theme 1",
                "config": {
                    "bg": "#FFFFFF",
                    "surface": "#F8F8FA",
                    "card": "#FFFFFF",
                    "text": "#18181B",
                    "muted": "#8E8E93",
                    "accent": "#F25C43",
                    "accent_hover": "#DC472E",
                    "accent_soft": "#FFF2F0",
                    "border": "#F0F0F4",
                    "header_bg": "#FFFFFF",
                    "header_text": "#18181B",
                    "header_style": "light",
                    "layout": "grid",
                    "font_ar": "Cairo",
                },
            },
        )

        with transaction.atomic():
            venue = Venue.objects.create(
                name=data["name"],
                slug=data["slug"],
                business_type=data.get(
                    "business_type", Venue.BusinessType.RESTAURANT
                ),
                default_lang=data.get("default_lang", "ar"),
                plan=default_plan,
                theme=default_theme,
                status=Venue.Status.ACTIVE,
            )
            VenueMember.objects.create(
                venue=venue,
                user=request.user,
                role=VenueMember.Role.OWNER,
            )

        from django.core.cache import cache

        cache.delete(f"auth:me:{request.user.id}")
        return Response(VenueSerializer(venue).data, status=status.HTTP_201_CREATED)


class VenueDetailView(TenantContextMixin, generics.RetrieveUpdateAPIView):
    """GET/PATCH /api/venues/<venue_id>/ — members read; only owners update."""

    serializer_class = VenueSerializer

    def get_permissions(self):
        if self.request.method in ("PUT", "PATCH"):
            return [IsVenueOwner()]
        return [IsVenueMember()]

    def get_object(self):
        return self.venue

    def perform_update(self, serializer):
        venue = serializer.save()
        from django.core.cache import cache
        from apps.core.bundle_views import invalidate_public_venue_cache

        invalidate_public_venue_cache(venue.slug)
        cache.delete(f"auth:me:{self.request.user.id}")


class VenueMemberViewSet(
    TenantContextMixin,
    mixins.ListModelMixin,
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    mixins.DestroyModelMixin,
    viewsets.GenericViewSet,
):
    """Owner-only management of venue staff/owners."""

    permission_classes = [IsVenueOwner]
    queryset = VenueMember.objects.select_related("user").order_by("created_at")
    serializer_class = VenueMemberSerializer
