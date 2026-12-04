"""Manufacturing, assignment, and redirect rules for physical Cartlab displays."""

import io
import re
import secrets
import zipfile
from dataclasses import dataclass

from django.conf import settings
from django.db import connection, transaction
from django.utils import timezone

from apps.core.models import Venue
from apps.core.tenancy import platform_admin_db_context, tenant_db_context

from .models import DeviceAssignment, DisplayDevice, Scan

_CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
_CODE_LENGTH = 5
_SERIAL_RE = re.compile(r"(\d+)$")
_SOURCE_RE = re.compile(r"^[a-z0-9_-]{0,32}$")


class DeviceError(Exception):
    """A business rule blocked a device inventory change."""


def generate_device_code() -> str:
    return "".join(secrets.choice(_CODE_ALPHABET) for _ in range(_CODE_LENGTH))


def _lock_serial_counter() -> None:
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock(hashtext('display_device_serial'))")


def _next_serial_start() -> int:
    last = (
        DisplayDevice.objects.order_by("-serial_number")
        .values_list("serial_number", flat=True)
        .first()
    )
    if not last:
        return 1
    match = _SERIAL_RE.search(last)
    return int(match.group(1)) + 1 if match else 1


def format_serial(number: int) -> str:
    width = 4 if number < 10000 else len(str(number))
    return f"CL-{number:0{width}d}"


def device_public_url(code: str) -> str:
    domain = getattr(settings, "PUBLIC_ROOT_DOMAIN", "cartlab.site")
    return f"https://{domain}/go/{code}"


def venue_public_url(slug: str) -> str:
    domain = getattr(settings, "PUBLIC_ROOT_DOMAIN", "cartlab.site")
    return f"https://{slug}.{domain}/"


@transaction.atomic
def manufacture_devices(count: int) -> list[DisplayDevice]:
    """Create `count` in-stock displays with unique random codes. Codes are never reused."""
    if count < 1 or count > 1000:
        raise DeviceError("Manufacture between 1 and 1000 displays at a time.")
    _lock_serial_counter()
    start = _next_serial_start()
    created: list[DisplayDevice] = []
    existing = set(DisplayDevice.objects.values_list("code", flat=True))
    for offset in range(count):
        code = generate_device_code()
        while code in existing:
            code = generate_device_code()
        existing.add(code)
        created.append(
            DisplayDevice(
                code=code,
                serial_number=format_serial(start + offset),
                status=DisplayDevice.Status.IN_STOCK,
            )
        )
    return DisplayDevice.objects.bulk_create(created)


def _current_assignment(device: DisplayDevice) -> DeviceAssignment | None:
    return (
        DeviceAssignment.objects.filter(device=device, is_current=True)
        .select_related("venue")
        .first()
    )


def _end_assignment(assignment: DeviceAssignment) -> None:
    assignment.is_current = False
    assignment.ended_at = timezone.now()
    assignment.save(update_fields=["is_current", "ended_at"])


@transaction.atomic
def assign_device(
    device: DisplayDevice,
    venue: Venue,
    *,
    actor=None,
    label: str = "",
    reassign: bool = False,
) -> DeviceAssignment:
    """
    Give an in-stock display to a business.

    Reassignment ends the open assignment first. A retired display is never reused.
    """
    device = DisplayDevice.objects.select_for_update().get(pk=device.pk)
    if device.status == DisplayDevice.Status.RETIRED:
        raise DeviceError("A retired display can never be assigned again.")
    current = _current_assignment(device)
    if current and not reassign:
        raise DeviceError("This display already has a business. Reassign it instead.")
    if device.status == DisplayDevice.Status.SUSPENDED and not reassign:
        raise DeviceError("Unsuspend or reassign this display before assigning it.")
    if current and reassign:
        _end_assignment(current)
    if device.status == DisplayDevice.Status.IN_STOCK and reassign and not current:
        raise DeviceError("This display is still in stock. Assign it instead of reassigning.")
    if venue.status != Venue.Status.ACTIVE:
        raise DeviceError("Assign displays only to an active business.")

    assignment = DeviceAssignment.objects.create(
        device=device,
        venue=venue,
        label=(label or "")[:64],
        is_current=True,
        assigned_by=actor if getattr(actor, "pk", None) else None,
    )
    device.status = DisplayDevice.Status.ASSIGNED
    device.save(update_fields=["status"])
    return assignment


@transaction.atomic
def unassign_device(device: DisplayDevice) -> DisplayDevice:
    device = DisplayDevice.objects.select_for_update().get(pk=device.pk)
    if device.status == DisplayDevice.Status.RETIRED:
        raise DeviceError("A retired display cannot return to stock.")
    current = _current_assignment(device)
    if current is None:
        raise DeviceError("This display is not assigned.")
    _end_assignment(current)
    device.status = DisplayDevice.Status.IN_STOCK
    device.save(update_fields=["status"])
    return device


@transaction.atomic
def suspend_device(device: DisplayDevice) -> DisplayDevice:
    device = DisplayDevice.objects.select_for_update().get(pk=device.pk)
    if device.status == DisplayDevice.Status.RETIRED:
        raise DeviceError("A retired display cannot be suspended.")
    if device.status != DisplayDevice.Status.ASSIGNED:
        raise DeviceError("Only an assigned display can be suspended.")
    device.status = DisplayDevice.Status.SUSPENDED
    device.save(update_fields=["status"])
    return device


@transaction.atomic
def retire_device(device: DisplayDevice) -> DisplayDevice:
    device = DisplayDevice.objects.select_for_update().get(pk=device.pk)
    if device.status == DisplayDevice.Status.RETIRED:
        raise DeviceError("This display is already retired.")
    current = _current_assignment(device)
    if current:
        _end_assignment(current)
    device.status = DisplayDevice.Status.RETIRED
    device.save(update_fields=["status"])
    return device


@dataclass
class RedirectResult:
    url: str = ""
    message: str = ""
    status_code: int = 404


def resolve_device_redirect(code: str, source: str = "") -> RedirectResult:
    """
    Resolve a permanent device code to the business's current subdomain.

    Uses a temporary redirect target. Callers must send HTTP 302, never 301.
    """
    clean_source = source if _SOURCE_RE.match(source or "") else ""
    with platform_admin_db_context():
        device = (
            DisplayDevice.objects.filter(code=code)
            .only("id", "code", "status")
            .first()
        )
        if device is None:
            return RedirectResult(message="This Cartlab display was not found.", status_code=404)
        if device.status != DisplayDevice.Status.ASSIGNED:
            return RedirectResult(
                message="This Cartlab display is not currently active.",
                status_code=404,
            )
        assignment = (
            DeviceAssignment.objects.filter(device=device, is_current=True)
            .select_related("venue")
            .first()
        )
        if assignment is None:
            return RedirectResult(message="Business not assigned.", status_code=404)
        venue = assignment.venue
        if venue.status != Venue.Status.ACTIVE:
            return RedirectResult(
                message="This business profile is unavailable.",
                status_code=404,
            )
        venue_id = venue.id
        slug = venue.slug
        device_id = device.id

    with tenant_db_context(venue_id):
        Scan.objects.create(
            venue_id=venue_id,
            device_id=device_id,
            source=clean_source,
        )
    return RedirectResult(url=venue_public_url(slug), status_code=302)


def render_qr_png(code: str) -> bytes:
    import qrcode

    image = qrcode.make(device_public_url(code), box_size=10, border=2)
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def render_qr_zip(devices: list[DisplayDevice]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for device in devices:
            filename = f"{device.serial_number}_{device.code}.png"
            archive.writestr(filename, render_qr_png(device.code))
    return buffer.getvalue()
