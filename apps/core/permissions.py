"""Multi-tenant RBAC permissions for ScanQR."""

from django.shortcuts import get_object_or_404
from rest_framework.permissions import BasePermission

from .models import Venue, VenueMember


def _resolve_venue_and_membership(request, view, allowed_roles: tuple[str, ...]) -> bool:
    user = request.user
    if not user or not user.is_authenticated or not user.is_active:
        return False

    venue_id = view.kwargs.get("venue_id")
    if not venue_id:
        return False

    venue = get_object_or_404(Venue, id=venue_id)
    request.venue = venue

    if getattr(user, "is_platform_admin", False):
        request.venue_member = None
        return True

    membership = VenueMember.objects.filter(
        venue_id=venue.id,
        user=user,
        role__in=allowed_roles,
    ).first()
    if membership is None:
        return False

    request.venue_member = membership
    return True


class IsVenueMember(BasePermission):
    """Allows authenticated `owner` or `staff` of the URL's `venue_id` (or platform admin)."""

    message = "You do not have access to this venue."

    def has_permission(self, request, view) -> bool:
        return _resolve_venue_and_membership(
            request,
            view,
            (VenueMember.Role.OWNER, VenueMember.Role.STAFF),
        )


class IsVenueOwner(BasePermission):
    """Allows only authenticated `owner` of the URL's `venue_id` (or platform admin)."""

    message = "Venue owner permission is required for this action."

    def has_permission(self, request, view) -> bool:
        return _resolve_venue_and_membership(
            request,
            view,
            (VenueMember.Role.OWNER,),
        )


class IsPlatformAdmin(BasePermission):
    """Restricts access strictly to verified platform admins."""

    message = "Platform admin permission is required."

    def has_permission(self, request, view) -> bool:
        user = request.user
        return bool(
            user
            and user.is_authenticated
            and user.is_active
            and getattr(user, "is_platform_admin", False)
        )
