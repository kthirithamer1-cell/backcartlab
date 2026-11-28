from django.db import models

from apps.core.tenancy import TenantManager, TenantModel


class Tag(TenantModel):
    class Kind(models.TextChoices):
        QR = "qr", "QR Code"
        NFC = "nfc", "NFC Tag"

    code = models.CharField(max_length=64, unique=True)
    kind = models.CharField(max_length=16, choices=Kind.choices, default=Kind.QR)
    table_label = models.CharField(max_length=64, blank=True, default="")
    open_section = models.CharField(max_length=64, blank=True, default="hub")

    class Meta:
        db_table = "tags"
        indexes = [
            models.Index(fields=["venue", "kind"], name="idx_tags_venue_kind"),
        ]

    def __str__(self) -> str:
        return f"{self.code} ({self.kind})"


class Scan(models.Model):
    id = models.BigAutoField(primary_key=True)
    venue = models.ForeignKey(
        "core.Venue",
        on_delete=models.CASCADE,
        related_name="scans",
    )
    tag = models.ForeignKey(
        Tag,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="scans",
    )
    source = models.CharField(max_length=32, blank=True, default="")
    visitor_id = models.UUIDField(null=True, blank=True)
    scanned_at = models.DateTimeField(auto_now_add=True)

    objects = TenantManager()

    class Meta:
        db_table = "scans"
        indexes = [
            models.Index(
                fields=["venue", "-scanned_at"],
                name="idx_scans_venue_time",
            ),
            models.Index(
                fields=["venue", "tag", "-scanned_at"],
                name="idx_scans_venue_tag_time",
            ),
        ]


class EngagementEvent(models.Model):
    class Kind(models.TextChoices):
        PAGE_VIEW = "page_view", "Page View"
        LINK_CLICK = "link_click", "Link Click"
        ITEM_VIEW = "item_view", "Item View"
        WIFI_VIEW = "wifi_view", "Wi-Fi View"

    id = models.BigAutoField(primary_key=True)
    venue = models.ForeignKey(
        "core.Venue",
        on_delete=models.CASCADE,
        related_name="engagement_events",
    )
    customer = models.ForeignKey(
        "loyalty.Customer",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="engagement_events",
    )
    link = models.ForeignKey(
        "site_builder.VenueLink",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="engagement_events",
    )
    section = models.ForeignKey(
        "site_builder.SiteSection",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="engagement_events",
    )
    item = models.ForeignKey(
        "menu.Item",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="engagement_events",
    )
    kind = models.CharField(max_length=32, choices=Kind.choices)
    created_at = models.DateTimeField(auto_now_add=True)

    objects = TenantManager()

    class Meta:
        db_table = "engagement_events"
        indexes = [
            models.Index(
                fields=["venue", "kind", "-id"],
                name="idx_engagement_venue_kind",
            ),
        ]
