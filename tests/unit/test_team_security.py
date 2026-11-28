"""Security unit tests for Team Invitations, Audit Logs, and RBAC hardening."""

from apps.core.models import (
    TeamAuditLog,
    VenueInvitation,
    VenueMember,
    generate_invitation_token,
    hash_invitation_token,
)
from apps.core.serializers import VenueMemberSerializer
from apps.core.team_views import (
    TeamAuditLogListView,
    VenueInvitationSerializer,
    VenueInvitationViewSet,
    VenueMemberSecurityViewSet,
    mask_phone,
    normalize_phone_e164,
)
from apps.core.permissions import IsVenueOwner


def test_invitation_token_is_256bit_and_only_stored_as_sha256_hash():
    raw, hashed = generate_invitation_token()
    assert len(raw) >= 40
    assert len(hashed) == 64
    assert hashed == hash_invitation_token(raw)
    assert raw != hashed
    # VenueInvitation model has token_hash, never raw token column
    field_names = {f.name for f in VenueInvitation._meta.get_fields()}
    assert "token_hash" in field_names
    assert "token" not in field_names


def test_phone_normalization_and_masking():
    assert normalize_phone_e164("22 123 456") == "+21622123456"
    assert normalize_phone_e164("+216 55 987 654") == "+21655987654"
    assert normalize_phone_e164("123") == ""
    assert mask_phone("+21622123456") == "+216 **** 56"


def test_venue_member_serializer_blocks_raw_user_id_idor():
    """Owners must NEVER attach arbitrary users by raw UUID; invitations are mandatory."""
    ser = VenueMemberSerializer()
    assert "user_id" not in ser.fields
    assert ser.fields["user"].read_only is True
    assert ser.fields["venue_id"].read_only is True


def test_team_endpoints_strictly_require_venue_owner():
    assert VenueMemberSecurityViewSet.permission_classes == [IsVenueOwner]
    assert VenueInvitationViewSet.permission_classes == [IsVenueOwner]
    assert TeamAuditLogListView.permission_classes == [IsVenueOwner]
    # Direct POST create is intentionally disabled on VenueMemberSecurityViewSet
    assert not hasattr(VenueMemberSecurityViewSet, "create")


def test_invitation_serializer_validates_phone_and_display_name():
    ser = VenueInvitationSerializer(
        data={
            "display_name": "Ahmed — Caisse",
            "phone_e164": "22 123 456",
            "role": VenueMember.Role.STAFF,
        }
    )
    assert ser.is_valid(), ser.errors
    assert ser.validated_data["phone_e164"] == "+21622123456"
    assert ser.fields["venue_id"].read_only is True
    assert TeamAuditLog._meta.db_table == "team_audit_logs"
    assert VenueInvitation._meta.db_table == "venue_invitations"
