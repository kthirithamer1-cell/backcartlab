"""Multi-tenant primitives: slug validation, TenantModel/Manager, and PostgreSQL RLS context."""

import re
import uuid
from contextlib import contextmanager
from typing import Iterator

from django.core.exceptions import ValidationError
from django.db import connection, models, transaction

SLUG_REGEX = re.compile(r"^[a-z0-9][a-z0-9-]{1,48}[a-z0-9]$")

RESERVED_SLUGS = frozenset(
    {
        "www",
        "app",
        "admin",
        "api",
        "auth",
        "billing",
        "cdn",
        "docs",
        "help",
        "mail",
        "media",
        "static",
        "status",
        "support",
        "t",
        "qr",
        "nfc",
        "webhook",
        "webhooks",
    }
)


def validate_venue_slug(value: str) -> None:
    """Validate subdomain-safe venue slug and reject reserved platform prefixes."""
    if value in RESERVED_SLUGS:
        raise ValidationError(f"'{value}' is a reserved platform subdomain.")
    if not SLUG_REGEX.match(value):
        raise ValidationError(
            "Slug must be 3-50 lowercase alphanumeric characters or hyphens, "
            "starting and ending with a letter or digit."
        )


class TimestampedModel(models.Model):
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class TenantQuerySet(models.QuerySet):
    """QuerySet enforcing explicit venue_id scoping."""

    def for_venue(self, venue_id: uuid.UUID | str):
        return self.filter(venue_id=venue_id)


class TenantManager(models.Manager.from_queryset(TenantQuerySet)):
    """Manager providing .for_venue(venue_id) on every tenant-owned model."""


class TenantModel(TimestampedModel):
    """Abstract base model for all venue-owned tables."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    venue = models.ForeignKey(
        "core.Venue",
        on_delete=models.CASCADE,
        db_index=True,
        related_name="%(app_label)s_%(class)s_set",
    )

    objects = TenantManager()

    class Meta:
        abstract = True


@contextmanager
def tenant_db_context(venue_id: uuid.UUID | str) -> Iterator[None]:
    """
    Execute tenant queries inside an atomic transaction with transaction-local
    PostgreSQL RLS context (`app.current_venue_id`).
    """
    with transaction.atomic():
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT set_config('app.current_venue_id', %s, true), "
                "set_config('app.is_platform_admin', 'false', true)",
                [str(venue_id)],
            )
        yield


@contextmanager
def platform_admin_db_context() -> Iterator[None]:
    """
    Execute cross-tenant platform admin queries inside an atomic transaction.
    Use ONLY after verifying `user.is_platform_admin is True`.
    """
    with transaction.atomic():
        with connection.cursor() as cursor:
            cursor.execute("SELECT set_config('app.is_platform_admin', 'true', true)")
        yield
