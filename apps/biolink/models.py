from django.db import models

from apps.core.tenancy import TenantManager, TenantModel, TimestampedModel


def default_working_hours() -> list[dict]:
    return [
        {"day": "Lundi", "open": "08:00", "close": "20:00", "closed": False},
        {"day": "Mardi", "open": "08:00", "close": "20:00", "closed": False},
        {"day": "Mercredi", "open": "08:00", "close": "20:00", "closed": False},
        {"day": "Jeudi", "open": "08:00", "close": "20:00", "closed": False},
        {"day": "Vendredi", "open": "08:00", "close": "20:00", "closed": False},
        {"day": "Samedi", "open": "09:00", "close": "21:00", "closed": False},
        {"day": "Dimanche", "open": "09:00", "close": "18:00", "closed": True},
    ]


class BusinessProfile(TimestampedModel):
    """
    1-to-1 Linkme-style digital business profile attached to a `core.Venue`.
    Rendered dynamically at `/p/<slug>` using one of 4 professional templates.
    """

    class Template(models.TextChoices):
        MINIMAL = "minimal", "Minimal"
        MODERN = "modern", "Modern"
        CREATIVE = "creative", "Creative"
        PROFESSIONAL = "professional", "Professional"
        AURORA = "aurora", "Aurora (SmartBio)"

    class FontFamily(models.TextChoices):
        SANS = "sans", "Sans (Moderne)"
        SERIF = "serif", "Serif (Élégant)"
        MODERN = "modern", "Geometric (Audacieux)"

    class ButtonStyle(models.TextChoices):
        PILL = "pill", "Pilule"
        ROUNDED = "rounded", "Arrondi"
        SHARP = "sharp", "Structuré"

    venue = models.OneToOneField(
        "core.Venue",
        on_delete=models.CASCADE,
        primary_key=True,
        related_name="business_profile",
    )
    display_name = models.CharField(max_length=160, blank=True, default="")
    tagline = models.CharField(max_length=200, blank=True, default="")
    about = models.TextField(blank=True, default="")
    logo_url = models.CharField(max_length=600, blank=True, default="")
    cover_url = models.CharField(max_length=600, blank=True, default="")

    # Design Studio
    template = models.CharField(
        max_length=24,
        choices=Template.choices,
        default=Template.MINIMAL,
    )
    primary_color = models.CharField(max_length=16, default="#6E1122")
    background_color = models.CharField(max_length=16, default="#FAF5EE")
    font_family = models.CharField(
        max_length=20,
        choices=FontFamily.choices,
        default=FontFamily.SANS,
    )
    button_style = models.CharField(
        max_length=20,
        choices=ButtonStyle.choices,
        default=ButtonStyle.PILL,
    )

    # Contact & Location
    phone = models.CharField(max_length=32, blank=True, default="")
    whatsapp = models.CharField(max_length=32, blank=True, default="")
    email = models.EmailField(blank=True, default="")
    address = models.CharField(max_length=260, blank=True, default="")
    google_maps_url = models.CharField(max_length=600, blank=True, default="")

    # Primary CTA
    cta_label = models.CharField(
        max_length=80, blank=True, default="Nous contacter sur WhatsApp"
    )
    cta_url = models.CharField(max_length=600, blank=True, default="")

    # Working hours & section toggles
    working_hours = models.JSONField(default=default_working_hours, blank=True)
    business_niche = models.CharField(max_length=32, blank=True, default="general")
    show_gallery = models.BooleanField(default=True)
    show_offers = models.BooleanField(default=True)
    show_loyalty = models.BooleanField(default=False)
    show_hours = models.BooleanField(default=True)
    show_location = models.BooleanField(default=True)
    show_branding = models.BooleanField(default=True)

    objects = TenantManager()

    class Meta:
        db_table = "biolink_profiles"

    def __str__(self) -> str:
        return f"Profile({self.display_name or self.venue_id} · {self.template})"


class ProfileLink(TenantModel):
    class Platform(models.TextChoices):
        INSTAGRAM = "instagram", "Instagram"
        FACEBOOK = "facebook", "Facebook"
        TIKTOK = "tiktok", "TikTok"
        YOUTUBE = "youtube", "YouTube"
        WHATSAPP = "whatsapp", "WhatsApp"
        WEBSITE = "website", "Site web"
        MAPS = "maps", "Google Maps"
        PHONE = "phone", "Téléphone"
        EMAIL = "email", "Email"
        CUSTOM = "custom", "Lien personnalisé"

    platform = models.CharField(
        max_length=24,
        choices=Platform.choices,
        default=Platform.INSTAGRAM,
    )
    label = models.CharField(max_length=120)
    url = models.CharField(max_length=600)
    sort_order = models.IntegerField(default=0)
    is_active = models.BooleanField(default=True)
    click_count = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = "biolink_links"
        ordering = ["sort_order", "created_at"]
        indexes = [
            models.Index(
                fields=["venue", "is_active", "sort_order"],
                name="idx_biolink_links_venue_order",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.platform}: {self.label}"


class ProfileGalleryItem(TenantModel):
    class Kind(models.TextChoices):
        IMAGE = "image", "Image"
        VIDEO = "video", "Video"

    kind = models.CharField(max_length=16, choices=Kind.choices, default=Kind.IMAGE)
    media_url = models.CharField(max_length=600)
    thumb_url = models.CharField(max_length=600, blank=True, default="")
    caption = models.CharField(max_length=200, blank=True, default="")
    sort_order = models.IntegerField(default=0)

    class Meta:
        db_table = "biolink_gallery"
        ordering = ["sort_order", "created_at"]
        indexes = [
            models.Index(
                fields=["venue", "sort_order"],
                name="idx_biolink_gallery_venue",
            ),
        ]


class ProfileOffer(TenantModel):
    """Products & services catalog item with optional price in DT."""

    title = models.CharField(max_length=160)
    description = models.TextField(blank=True, default="")
    price = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    image_url = models.CharField(max_length=600, blank=True, default="")
    category = models.CharField(max_length=80, blank=True, default="")
    cta_url = models.CharField(max_length=600, blank=True, default="")
    sort_order = models.IntegerField(default=0)
    is_available = models.BooleanField(default=True)

    class Meta:
        db_table = "biolink_offers"
        ordering = ["sort_order", "created_at"]
        indexes = [
            models.Index(
                fields=["venue", "is_available", "sort_order"],
                name="idx_biolink_offers_venue",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.title} ({self.price} DT)" if self.price is not None else self.title


class ProfileEvent(TenantModel):
    """Lightweight visitor and click analytics for each business profile."""

    class Kind(models.TextChoices):
        PAGE_VIEW = "page_view", "Page View"
        LINK_CLICK = "link_click", "Link Click"
        CTA_CLICK = "cta_click", "CTA Click"
        OFFER_CLICK = "offer_click", "Offer Click"

    kind = models.CharField(max_length=24, choices=Kind.choices)
    link = models.ForeignKey(
        ProfileLink,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="events",
    )
    source = models.CharField(max_length=32, blank=True, default="direct")

    class Meta:
        db_table = "biolink_events"
        ordering = ["-created_at"]
        indexes = [
            models.Index(
                fields=["venue", "kind", "-created_at"],
                name="idx_biolink_events_venue_kind",
            ),
        ]
