from rest_framework import serializers

from .models import Plan, SiteTheme, User, Venue, VenueMember


class PlanSerializer(serializers.ModelSerializer):
    class Meta:
        model = Plan
        fields = ["code", "name", "price_monthly", "max_venues", "features"]


class SiteThemeSerializer(serializers.ModelSerializer):
    class Meta:
        model = SiteTheme
        fields = ["code", "name", "config"]


def _load_venue_ui_config(venue: Venue) -> dict[str, str]:
    """Load both `_cfg` (menu_layout) and `_brand` (brand_design) in ONE single SQL query."""
    cached = getattr(venue, "_cached_ui_cfg", None)
    if cached is not None:
        return cached
    from apps.site_builder.models import SiteSectionTranslation

    rows = dict(
        SiteSectionTranslation.objects.for_venue(venue.id)
        .filter(section__type="menu", lang__in=["_cfg", "_brand"])
        .values_list("lang", "body")
    )
    venue._cached_ui_cfg = rows
    return rows


def _get_venue_menu_layout(venue: Venue) -> str:
    """Resolve per-venue menu_layout override ('grid' | 'list') without schema changes."""
    cfg = _load_venue_ui_config(venue).get("_cfg")
    if cfg in {"grid", "list"}:
        return cfg
    theme_cfg = getattr(getattr(venue, "theme", None), "config", None) or {}
    fallback = theme_cfg.get("menu_layout") or theme_cfg.get("layout") or "grid"
    return fallback if fallback in {"grid", "list"} else "grid"


def _set_venue_menu_layout(venue: Venue, layout: str) -> None:
    from apps.site_builder.models import SiteSection, SiteSectionTranslation

    section, _ = SiteSection.objects.for_venue(venue.id).get_or_create(
        venue=venue,
        type=SiteSection.Type.MENU,
        defaults={"sort_order": 0, "is_visible": False},
    )
    SiteSectionTranslation.objects.update_or_create(
        venue=venue,
        section=section,
        lang="_cfg",
        defaults={"title": "menu_layout", "body": layout},
    )


class PublicVenueSerializer(serializers.ModelSerializer):
    """Safe public representation of a venue for [slug].yourdomain.com."""

    theme = SiteThemeSerializer(read_only=True)
    wifi = serializers.SerializerMethodField()
    loyalty_summary = serializers.SerializerMethodField()
    social_links = serializers.SerializerMethodField()
    location = serializers.SerializerMethodField()
    opening_hours = serializers.SerializerMethodField()
    menu_layout = serializers.SerializerMethodField()
    brand_design = serializers.SerializerMethodField()

    class Meta:
        model = Venue
        fields = [
            "id",
            "slug",
            "name",
            "business_type",
            "default_lang",
            "timezone",
            "theme",
            "menu_layout",
            "brand_design",
            "status",
            "animations_enabled",
            "wifi",
            "loyalty_summary",
            "social_links",
            "location",
            "opening_hours",
        ]
        read_only_fields = fields

    def get_menu_layout(self, obj: Venue) -> str:
        return _get_venue_menu_layout(obj)

    def get_brand_design(self, obj: Venue):
        import json
        from apps.core.design_views import sanitize_brand_design

        raw = _load_venue_ui_config(obj).get("_brand")
        if not raw:
            return None
        try:
            parsed = json.loads(raw)
            return sanitize_brand_design(parsed) if isinstance(parsed, dict) else None
        except Exception:
            return None

    def get_wifi(self, obj: Venue):
        wifi = getattr(obj, "wifi", None)
        if wifi and wifi.is_enabled and wifi.ssid:
            return {
                "ssid": wifi.ssid,
                "password": wifi.password,
                "security": wifi.security,
            }
        return None

    def get_loyalty_summary(self, obj: Venue):
        program = getattr(obj, "loyalty_program", None)
        if program:
            return {
                "stamps_required": program.stamps_required,
                "reward_text": program.reward_text,
            }
        return None

    def get_social_links(self, obj: Venue):
        from apps.site_builder.models import VenueLink

        return [
            {"id": str(link.id), "kind": link.kind, "url": link.url}
            for link in VenueLink.objects.for_venue(obj.id).order_by("created_at")
        ]

    def get_location(self, obj: Venue):
        from apps.site_builder.models import VenueLocation

        loc = VenueLocation.objects.for_venue(obj.id).first()
        if not loc or (not loc.address and loc.latitude is None):
            return None
        return {
            "address": loc.address,
            "latitude": str(loc.latitude) if loc.latitude is not None else None,
            "longitude": str(loc.longitude) if loc.longitude is not None else None,
        }

    def get_opening_hours(self, obj: Venue):
        from apps.site_builder.models import OpeningHour

        return [
            {
                "weekday": h.weekday,
                "opens_at": h.opens_at.strftime("%H:%M"),
                "closes_at": h.closes_at.strftime("%H:%M"),
            }
            for h in OpeningHour.objects.for_venue(obj.id).order_by("weekday", "opens_at")
        ]


class VenueSerializer(serializers.ModelSerializer):
    theme_code = serializers.PrimaryKeyRelatedField(
        source="theme",
        queryset=SiteTheme.objects.all(),
    )
    plan_code = serializers.PrimaryKeyRelatedField(
        source="plan",
        queryset=Plan.objects.all(),
        read_only=False,
    )
    menu_layout = serializers.ChoiceField(
        choices=["grid", "list"],
        required=False,
    )

    class Meta:
        model = Venue
        fields = [
            "id",
            "slug",
            "name",
            "business_type",
            "default_lang",
            "timezone",
            "theme_code",
            "menu_layout",
            "plan_code",
            "status",
            "animations_enabled",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "status", "created_at", "updated_at"]

    def to_representation(self, instance: Venue):
        from apps.core.design_views import get_venue_brand_design

        data = super().to_representation(instance)
        data["menu_layout"] = _get_venue_menu_layout(instance)
        data["brand_design"] = get_venue_brand_design(instance)
        return data

    def update(self, instance: Venue, validated_data: dict):
        old_theme_id = instance.theme_id
        menu_layout = validated_data.pop("menu_layout", None)
        venue = super().update(instance, validated_data)
        if menu_layout in {"grid", "list"}:
            _set_venue_menu_layout(venue, menu_layout)

        # If the owner switched visual themes while a custom `_brand` design exists,
        # update `_brand`'s color palette to match the newly chosen theme while
        # preserving their uploaded cover photos, taglines, and specialties.
        if venue.theme_id != old_theme_id and venue.theme_id:
            import json
            from apps.site_builder.models import SiteSectionTranslation

            brand_row = (
                SiteSectionTranslation.objects.for_venue(venue.id)
                .filter(section__type="menu", lang="_brand")
                .first()
            )
            if brand_row and brand_row.body:
                try:
                    design = json.loads(brand_row.body)
                    if isinstance(design, dict):
                        cfg = venue.theme.config or {}
                        color_map = {
                            "bg": cfg.get("bg"),
                            "surface": cfg.get("surface"),
                            "card": cfg.get("card"),
                            "text": cfg.get("text"),
                            "muted": cfg.get("muted"),
                            "accent": cfg.get("accent"),
                            "accent_hover": cfg.get("accent_hover"),
                            "accent_soft": cfg.get("accent_soft"),
                            "border": cfg.get("border"),
                            "header_from": cfg.get("header_bg"),
                            "header_to": cfg.get("header_bg"),
                            "header_text": cfg.get("header_text"),
                            "header_style": cfg.get("header_style"),
                        }
                        for k, v in color_map.items():
                            if v:
                                design[k] = v
                        if venue.theme_id == "espresso_dark":
                            design["hub_style"] = "dark_lounge"
                        elif design.get("hub_style") == "dark_lounge":
                            design["hub_style"] = "bistro_fresh"
                        brand_row.body = json.dumps(design, ensure_ascii=False)
                        brand_row.save(update_fields=["body", "updated_at"])
                        if hasattr(venue, "_cached_ui_cfg"):
                            delattr(venue, "_cached_ui_cfg")
                except Exception:
                    pass

        return venue


class UserSerializer(serializers.ModelSerializer):
    """Never expose password hashes or allow self-escalation to platform admin."""

    class Meta:
        model = User
        fields = ["id", "email", "phone_e164", "is_active", "created_at"]
        read_only_fields = ["id", "is_active", "created_at"]

    def validate_phone_e164(self, value: str) -> str:
        cleaned = value.strip().replace(" ", "")
        if len(cleaned) < 6 or len(cleaned) > 20:
            raise serializers.ValidationError(
                "Le numéro de téléphone doit contenir entre 6 et 20 caractères."
            )
        qs = User.objects.filter(phone_e164=cleaned)
        if self.instance is not None:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError(
                "Ce numéro de téléphone est déjà associé à un autre compte."
            )
        return cleaned


class VenueMemberSerializer(serializers.ModelSerializer):
    user = UserSerializer(read_only=True)

    class Meta:
        model = VenueMember
        fields = ["id", "venue_id", "user", "role", "display_name", "created_at"]
        read_only_fields = ["id", "venue_id", "user", "created_at"]
