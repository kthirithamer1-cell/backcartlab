from django.core.validators import URLValidator
from django.db import models
from django.db.models import Q

from apps.core.tenancy import TenantManager, TenantModel, TimestampedModel


class SiteSection(TenantModel):
    class Type(models.TextChoices):
        HERO = "hero", "Hero"
        MENU = "menu", "Menu"
        GALLERY = "gallery", "Gallery"
        ABOUT = "about", "About"
        HOURS = "hours", "Hours"
        LOCATION = "location", "Location"
        LINKS = "links", "Links"

    type = models.CharField(max_length=32, choices=Type.choices)
    sort_order = models.IntegerField(default=0)
    is_visible = models.BooleanField(default=True)
    cover_media = models.ForeignKey(
        "media_assets.Media",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="covered_sections",
    )

    class Meta:
        db_table = "site_sections"
        ordering = ["sort_order", "created_at"]
        indexes = [
            models.Index(
                fields=["venue", "is_visible", "sort_order"],
                name="idx_sections_venue_order",
            ),
        ]


class SiteSectionTranslation(TenantModel):
    section = models.ForeignKey(
        SiteSection,
        on_delete=models.CASCADE,
        related_name="translations",
    )
    lang = models.CharField(max_length=10)
    title = models.CharField(max_length=200, blank=True, default="")
    body = models.TextField(blank=True, default="")

    class Meta:
        db_table = "site_section_translations"
        constraints = [
            models.UniqueConstraint(
                fields=["section", "lang"],
                name="uq_site_section_trans_lang",
            )
        ]


class SectionMedia(TenantModel):
    section = models.ForeignKey(
        SiteSection,
        on_delete=models.CASCADE,
        related_name="section_media",
    )
    media = models.ForeignKey(
        "media_assets.Media",
        on_delete=models.CASCADE,
        related_name="section_links",
    )
    sort_order = models.IntegerField(default=0)

    class Meta:
        db_table = "section_media"
        ordering = ["sort_order"]
        constraints = [
            models.UniqueConstraint(
                fields=["section", "media"],
                name="uq_section_media_sec_media",
            )
        ]


class VenueLink(TenantModel):
    kind = models.CharField(max_length=40)
    url = models.URLField(
        max_length=500,
        validators=[URLValidator(schemes=["http", "https"])],
    )

    class Meta:
        db_table = "venue_links"
        indexes = [
            models.Index(fields=["venue", "kind"], name="idx_venue_links_venue_kind"),
        ]


class VenueLocation(TimestampedModel):
    venue = models.OneToOneField(
        "core.Venue",
        on_delete=models.CASCADE,
        primary_key=True,
        related_name="location",
    )
    address = models.TextField(blank=True, default="")
    latitude = models.DecimalField(
        max_digits=9, decimal_places=6, null=True, blank=True
    )
    longitude = models.DecimalField(
        max_digits=9, decimal_places=6, null=True, blank=True
    )

    objects = TenantManager()

    class Meta:
        db_table = "venue_locations"


class OpeningHour(TenantModel):
    weekday = models.SmallIntegerField()
    opens_at = models.TimeField()
    closes_at = models.TimeField()

    class Meta:
        db_table = "opening_hours"
        ordering = ["weekday", "opens_at"]
        constraints = [
            models.CheckConstraint(
                condition=Q(weekday__gte=0, weekday__lte=6),
                name="chk_opening_hours_weekday_0_6",
            )
        ]
        indexes = [
            models.Index(
                fields=["venue", "weekday"],
                name="idx_opening_hours_venue_day",
            ),
        ]


class VenueWifi(TimestampedModel):
    class Security(models.TextChoices):
        WPA = "WPA", "WPA/WPA2"
        WEP = "WEP", "WEP"
        NOPASS = "nopass", "Open (No Password)"

    venue = models.OneToOneField(
        "core.Venue",
        on_delete=models.CASCADE,
        primary_key=True,
        related_name="wifi",
    )
    ssid = models.CharField(max_length=64, blank=True, default="")
    password = models.CharField(max_length=128, blank=True, default="")
    security = models.CharField(
        max_length=16,
        choices=Security.choices,
        default=Security.WPA,
    )
    is_enabled = models.BooleanField(default=False)

    objects = TenantManager()

    class Meta:
        db_table = "venue_wifi"

    def __str__(self) -> str:
        return f"Wi-Fi {self.ssid or '(unset)'} ({self.venue_id})"
