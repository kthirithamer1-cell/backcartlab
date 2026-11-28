"""Platform Admin API views for Plans, SiteThemes, and Venues."""

from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from .models import Plan, SiteTheme, Venue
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


class AdminVenueViewSet(PlatformAdminMixin, viewsets.ModelViewSet):
    queryset = Venue.objects.select_related("theme", "plan").order_by("-created_at")
    serializer_class = VenueSerializer

    @action(detail=True, methods=["post"])
    def suspend(self, request, pk=None):
        venue = self.get_object()
        venue.status = Venue.Status.SUSPENDED
        venue.save(update_fields=["status", "updated_at"])
        return Response(VenueSerializer(venue).data, status=status.HTTP_200_OK)

    @action(detail=True, methods=["post"])
    def activate(self, request, pk=None):
        venue = self.get_object()
        venue.status = Venue.Status.ACTIVE
        venue.save(update_fields=["status", "updated_at"])
        return Response(VenueSerializer(venue).data, status=status.HTTP_200_OK)
