import hashlib
import secrets
import uuid
from datetime import timedelta

from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.db import models
from django.utils import timezone

from .tenancy import TenantManager, TenantModel, TimestampedModel, validate_venue_slug


class Plan(TimestampedModel):
    code = models.CharField(max_length=50, primary_key=True)
    name = models.CharField(max_length=120)
    price_monthly = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    max_venues = models.PositiveIntegerField(default=1)
    features = models.JSONField(default=dict, blank=True)

    class Meta:
        db_table = "plans"

    def __str__(self) -> str:
        return f"{self.name} ({self.code})"


class SiteTheme(TimestampedModel):
    code = models.CharField(max_length=50, primary_key=True)
    name = models.CharField(max_length=120)
    config = models.JSONField(default=dict, blank=True)

    class Meta:
        db_table = "site_themes"

    def __str__(self) -> str:
        return f"{self.name} ({self.code})"


class Venue(TimestampedModel):
    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        SUSPENDED = "suspended", "Suspended"
        PENDING = "pending", "Pending"

    class BusinessType(models.TextChoices):
        RESTAURANT = "restaurant", "Restaurant / Café"
        BUSINESS = "business", "Entreprise / Mini-site"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    slug = models.SlugField(
        max_length=50,
        unique=True,
        validators=[validate_venue_slug],
    )
    name = models.CharField(max_length=160)
    business_type = models.CharField(
        max_length=20,
        choices=BusinessType.choices,
        default=BusinessType.RESTAURANT,
        db_index=True,
    )
    default_lang = models.CharField(max_length=10, default="ar")
    timezone = models.CharField(max_length=64, default="UTC")
    theme = models.ForeignKey(
        SiteTheme,
        on_delete=models.PROTECT,
        db_column="theme_code",
        related_name="venues",
    )
    plan = models.ForeignKey(
        Plan,
        on_delete=models.PROTECT,
        db_column="plan_code",
        related_name="venues",
    )
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.ACTIVE,
        db_index=True,
    )
    animations_enabled = models.BooleanField(default=True)

    class Meta:
        db_table = "venues"

    def __str__(self) -> str:
        return f"{self.name} ({self.slug})"


class UserManager(BaseUserManager["User"]):
    def create_user(
        self,
        phone_e164: str,
        password: str | None = None,
        email: str | None = None,
        **extra_fields,
    ) -> "User":
        if not phone_e164:
            raise ValueError("phone_e164 is required")
        normalized_email = self.normalize_email(email) if email else None
        user = self.model(phone_e164=phone_e164, email=normalized_email, **extra_fields)
        if password:
            user.set_password(password)
        else:
            user.set_unusable_password()
        user.save(using=self._db)
        return user

    def create_superuser(
        self,
        phone_e164: str,
        password: str,
        email: str | None = None,
        **extra_fields,
    ) -> "User":
        extra_fields.setdefault("is_platform_admin", True)
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("is_active", True)
        return self.create_user(
            phone_e164=phone_e164,
            password=password,
            email=email,
            **extra_fields,
        )


class User(AbstractBaseUser, PermissionsMixin, TimestampedModel):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    email = models.EmailField(unique=True, null=True, blank=True)
    phone_e164 = models.CharField(max_length=20, unique=True)
    is_platform_admin = models.BooleanField(default=False)
    is_staff = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)

    objects = UserManager()

    USERNAME_FIELD = "phone_e164"
    REQUIRED_FIELDS = ["email"]

    class Meta:
        db_table = "users"

    def __str__(self) -> str:
        return self.email or self.phone_e164


class VenueMember(TimestampedModel):
    class Role(models.TextChoices):
        OWNER = "owner", "Owner"
        STAFF = "staff", "Staff"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    venue = models.ForeignKey(
        Venue,
        on_delete=models.CASCADE,
        related_name="members",
    )
    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="venue_memberships",
    )
    role = models.CharField(max_length=20, choices=Role.choices)
    display_name = models.CharField(max_length=120, blank=True, default="")

    objects = TenantManager()

    class Meta:
        db_table = "venue_members"
        constraints = [
            models.UniqueConstraint(
                fields=["venue", "user"],
                name="uq_venue_members_venue_user",
            )
        ]

    def __str__(self) -> str:
        return f"{self.user} -> {self.venue.slug} ({self.role})"


def hash_invitation_token(raw_token: str) -> str:
    """One-way SHA-256 hash so raw invitation tokens are never stored in the DB."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def generate_invitation_token() -> tuple[str, str]:
    """Generate a 256-bit cryptographically secure token and its SHA-256 hash."""
    raw = secrets.token_urlsafe(32)
    return raw, hash_invitation_token(raw)


def default_invitation_expiry():
    return timezone.now() + timedelta(hours=48)


class VenueInvitation(TenantModel):
    """
    Single-use, 48h-expiring, SHA-256 hashed team invitation.
    Prevents password sharing and account takeover across venues.
    """

    display_name = models.CharField(max_length=120)
    phone_e164 = models.CharField(max_length=20, db_index=True)
    role = models.CharField(
        max_length=20,
        choices=VenueMember.Role.choices,
        default=VenueMember.Role.STAFF,
    )
    token_hash = models.CharField(max_length=64, unique=True, db_index=True)
    invited_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="sent_venue_invitations",
    )
    expires_at = models.DateTimeField(default=default_invitation_expiry)
    accepted_at = models.DateTimeField(null=True, blank=True)
    accepted_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="accepted_venue_invitations",
    )
    revoked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "venue_invitations"
        ordering = ["-created_at"]
        indexes = [
            models.Index(
                fields=["venue", "phone_e164"],
                name="idx_venue_inv_venue_phone",
            ),
        ]

    @property
    def is_pending(self) -> bool:
        return (
            self.accepted_at is None
            and self.revoked_at is None
            and self.expires_at > timezone.now()
        )

    def __str__(self) -> str:
        return f"Invite {self.display_name} ({self.phone_e164}) -> {self.venue_id}"


class TeamAuditLog(TenantModel):
    """Append-only security audit trail for all team access changes."""

    class Action(models.TextChoices):
        INVITE_CREATED = "invite_created", "Invitation créée"
        INVITE_REVOKED = "invite_revoked", "Invitation annulée"
        INVITE_ACCEPTED = "invite_accepted", "Invitation acceptée"
        ROLE_CHANGED = "role_changed", "Rôle modifié"
        MEMBER_REMOVED = "member_removed", "Accès retiré"

    actor = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="team_audit_actions",
    )
    action = models.CharField(max_length=32, choices=Action.choices)
    target_phone = models.CharField(max_length=20, blank=True, default="")
    metadata = models.JSONField(default=dict, blank=True)

    class Meta:
        db_table = "team_audit_logs"
        ordering = ["-created_at"]
        indexes = [
            models.Index(
                fields=["venue", "-created_at"],
                name="idx_team_audit_venue_created",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.action} ({self.target_phone}) @ {self.venue_id}"
