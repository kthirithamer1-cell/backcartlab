"""Platform-admin inventory for physical displays, plus the permanent /go/<code> redirect."""

from django.db.models import Count
from django.http import HttpResponse, HttpResponseRedirect
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.admin_views import PlatformAdminMixin
from apps.core.models import Venue
from apps.core.permissions import IsVenueMember
from apps.core.tenancy import platform_admin_db_context
from apps.core.views import TenantContextMixin

from .devices import (
    DeviceError,
    assign_device,
    device_public_url,
    manufacture_devices,
    render_qr_png,
    render_qr_zip,
    resolve_device_redirect,
    retire_device,
    suspend_device,
    unassign_device,
)
from .models import DeviceAssignment, DisplayDevice, Scan


class DisplayDeviceSerializer(serializers.ModelSerializer):
    business_name = serializers.SerializerMethodField()
    business_slug = serializers.SerializerMethodField()
    venue_id = serializers.SerializerMethodField()
    label = serializers.SerializerMethodField()
    url = serializers.SerializerMethodField()

    class Meta:
        model = DisplayDevice
        fields = [
            "id",
            "serial_number",
            "code",
            "status",
            "url",
            "business_name",
            "business_slug",
            "venue_id",
            "label",
            "created_at",
        ]

    def _current(self, obj: DisplayDevice):
        cached = getattr(obj, "current_assignments", None)
        if cached is not None:
            return cached[0] if cached else None
        return (
            obj.assignments.filter(is_current=True).select_related("venue").first()
        )

    def get_business_name(self, obj) -> str | None:
        current = self._current(obj)
        return current.venue.name if current else None

    def get_business_slug(self, obj) -> str | None:
        current = self._current(obj)
        return current.venue.slug if current else None

    def get_venue_id(self, obj):
        current = self._current(obj)
        return current.venue_id if current else None

    def get_label(self, obj) -> str:
        current = self._current(obj)
        return current.label if current else ""

    def get_url(self, obj) -> str:
        return device_public_url(obj.code)


class DeviceAssignmentSerializer(serializers.ModelSerializer):
    serial_number = serializers.CharField(source="device.serial_number", read_only=True)
    business_name = serializers.CharField(source="venue.name", read_only=True)
    business_slug = serializers.CharField(source="venue.slug", read_only=True)

    class Meta:
        model = DeviceAssignment
        fields = [
            "id",
            "serial_number",
            "venue_id",
            "business_name",
            "business_slug",
            "label",
            "assigned_at",
            "ended_at",
            "is_current",
        ]


def _device_queryset():
    return DisplayDevice.objects.prefetch_related("assignments__venue").order_by(
        "serial_number"
    )


class AdminDisplayDeviceViewSet(PlatformAdminMixin, viewsets.ReadOnlyModelViewSet):
    """
    Cartlab admin inventory.

    Business owners cannot assign, transfer, or manufacture displays.
    """

    serializer_class = DisplayDeviceSerializer
    queryset = DisplayDevice.objects.none()

    def get_queryset(self):
        return _device_queryset()

    @action(detail=False, methods=["get"])
    def summary(self, request):
        now = timezone.now()
        month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        counts = {
            row["status"]: row["n"]
            for row in DisplayDevice.objects.values("status").annotate(n=Count("id"))
        }
        manufactured = sum(counts.values())
        return Response(
            {
                "manufactured": manufactured,
                "assigned": counts.get(DisplayDevice.Status.ASSIGNED, 0),
                "in_stock": counts.get(DisplayDevice.Status.IN_STOCK, 0),
                "suspended": counts.get(DisplayDevice.Status.SUSPENDED, 0),
                "retired": counts.get(DisplayDevice.Status.RETIRED, 0),
                "new_assignments_this_month": DeviceAssignment.objects.filter(
                    assigned_at__gte=month_start
                ).count(),
            }
        )

    @action(detail=False, methods=["post"])
    def generate(self, request):
        try:
            count = int(request.data.get("count", 1))
        except (TypeError, ValueError):
            return Response({"detail": "count must be an integer."}, status=400)
        try:
            devices = manufacture_devices(count)
        except DeviceError as exc:
            return Response({"detail": str(exc)}, status=400)
        fresh = _device_queryset().filter(pk__in=[d.pk for d in devices])
        return Response(
            DisplayDeviceSerializer(fresh, many=True).data,
            status=status.HTTP_201_CREATED,
        )

    @action(detail=True, methods=["post"])
    def assign(self, request, pk=None):
        return self._bind(request, reassign=False)

    @action(detail=True, methods=["post"])
    def reassign(self, request, pk=None):
        return self._bind(request, reassign=True)

    def _bind(self, request, *, reassign: bool):
        device = self.get_object()
        venue = get_object_or_404(Venue, pk=request.data.get("venue_id"))
        label = str(request.data.get("label") or "")
        try:
            assign_device(
                device,
                venue,
                actor=request.user,
                label=label,
                reassign=reassign,
            )
        except DeviceError as exc:
            return Response({"detail": str(exc)}, status=400)
        return Response(DisplayDeviceSerializer(self.get_object()).data)

    @action(detail=True, methods=["post"])
    def unassign(self, request, pk=None):
        return self._mutate(unassign_device)

    @action(detail=True, methods=["post"])
    def suspend(self, request, pk=None):
        return self._mutate(suspend_device)

    @action(detail=True, methods=["post"])
    def retire(self, request, pk=None):
        return self._mutate(retire_device)

    def _mutate(self, operation):
        try:
            operation(self.get_object())
        except DeviceError as exc:
            return Response({"detail": str(exc)}, status=400)
        return Response(DisplayDeviceSerializer(self.get_object()).data)

    @action(detail=True, methods=["get"])
    def history(self, request, pk=None):
        device = self.get_object()
        rows = device.assignments.select_related("venue", "device").order_by("-assigned_at")
        return Response(DeviceAssignmentSerializer(rows, many=True).data)

    @action(detail=True, methods=["get"])
    def qr(self, request, pk=None):
        device = self.get_object()
        png = render_qr_png(device.code)
        response = HttpResponse(png, content_type="image/png")
        response["Content-Disposition"] = f'inline; filename="{device.serial_number}.png"'
        return response

    @action(detail=False, methods=["get"], url_path="export-qr")
    def export_qr(self, request):
        status_filter = request.query_params.get("status")
        devices = list(self.get_queryset())
        if status_filter:
            devices = [d for d in devices if d.status == status_filter]
        if not devices:
            return Response({"detail": "No displays match this export."}, status=404)
        if len(devices) > 1000:
            devices = devices[:1000]
        payload = render_qr_zip(devices)
        response = HttpResponse(payload, content_type="application/zip")
        response["Content-Disposition"] = 'attachment; filename="cartlab-qr-codes.zip"'
        return response

    @action(detail=False, methods=["get"], url_path="programming-sheet")
    def programming_sheet(self, request):
        """URLs to write onto NTAG215 tags. The server cannot program the tags itself."""
        status_filter = request.query_params.get("status") or DisplayDevice.Status.IN_STOCK
        devices = self.get_queryset().filter(status=status_filter)
        return Response(
            [
                {
                    "serial_number": device.serial_number,
                    "code": device.code,
                    "url": device_public_url(device.code),
                }
                for device in devices
            ]
        )


class DeviceGoRedirectView(APIView):
    """
    GET /go/<code>

    Permanent printed URL. Always a temporary 302 to the business's current slug.
    """

    permission_classes = [AllowAny]
    authentication_classes: list = []

    def get(self, request, code: str):
        source = str(request.query_params.get("source") or "")
        result = resolve_device_redirect(code, source=source)
        if result.url:
            return HttpResponseRedirect(result.url)
        return HttpResponse(result.message, status=result.status_code)


class VenueDisplayListView(TenantContextMixin, APIView):
    """Read-only list of displays assigned to this business. Owners cannot transfer them."""

    permission_classes = [IsVenueMember]

    def get(self, request, venue_id=None):
        with platform_admin_db_context():
            assignments = (
                DeviceAssignment.objects.filter(venue_id=self.venue_id, is_current=True)
                .select_related("device")
                .order_by("device__serial_number")
            )
            device_ids = [row.device_id for row in assignments]
            scan_counts = {
                row["device_id"]: row["n"]
                for row in Scan.objects.filter(
                    device_id__in=device_ids,
                    venue_id=self.venue_id,
                )
                .values("device_id")
                .annotate(n=Count("id"))
            }
        payload = []
        for row in assignments:
            payload.append(
                {
                    "id": row.device_id,
                    "serial_number": row.device.serial_number,
                    "code": row.device.code,
                    "status": row.device.status,
                    "label": row.label,
                    "url": device_public_url(row.device.code),
                    "scan_count": scan_counts.get(row.device_id, 0),
                }
            )
        return Response(payload)
