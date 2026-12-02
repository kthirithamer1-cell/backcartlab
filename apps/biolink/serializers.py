import re

from django.core.validators import URLValidator
from rest_framework import serializers

from .models import (
    BusinessProfile,
    ProfileGalleryItem,
    ProfileLink,
    ProfileOffer,
)

HEX_COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")


def validate_safe_url_or_media(value: str, *, allow_contact_schemes: bool = False) -> str:
    cleaned = (value or "").strip()
    if not cleaned:
        return ""
    if cleaned.startswith(("/media/", "/api/media/", "venues/")):
        if ".." in cleaned:
            raise serializers.ValidationError("Chemin média invalide.")
        return cleaned
    if allow_contact_schemes and cleaned.startswith(("tel:", "mailto:")):
        return cleaned
    URLValidator(schemes=["http", "https"])(cleaned)
    return cleaned


class BusinessProfileSerializer(serializers.ModelSerializer):
    venue_slug = serializers.CharField(source="venue.slug", read_only=True)
    venue_name = serializers.CharField(source="venue.name", read_only=True)

    class Meta:
        model = BusinessProfile
        fields = [
            "venue_id",
            "venue_slug",
            "venue_name",
            "display_name",
            "tagline",
            "about",
            "logo_url",
            "cover_url",
            "template",
            "primary_color",
            "background_color",
            "font_family",
            "button_style",
            "phone",
            "whatsapp",
            "email",
            "address",
            "google_maps_url",
            "cta_label",
            "cta_url",
            "working_hours",
            "business_niche",
            "show_gallery",
            "show_offers",
            "show_loyalty",
            "show_hours",
            "show_location",
            "show_branding",
            "updated_at",
        ]
        read_only_fields = ["venue_id", "venue_slug", "venue_name", "updated_at"]

    def validate_primary_color(self, value: str) -> str:
        v = (value or "").strip()
        if not HEX_COLOR_RE.match(v):
            raise serializers.ValidationError("Couleur hexadécimale invalide (ex : #6E1122).")
        return v

    def validate_background_color(self, value: str) -> str:
        v = (value or "").strip()
        if not HEX_COLOR_RE.match(v):
            raise serializers.ValidationError("Couleur hexadécimale invalide (ex : #FAF5EE).")
        return v

    def validate_logo_url(self, value: str) -> str:
        return validate_safe_url_or_media(value)

    def validate_cover_url(self, value: str) -> str:
        return validate_safe_url_or_media(value)

    def validate_google_maps_url(self, value: str) -> str:
        return validate_safe_url_or_media(value)

    def validate_cta_url(self, value: str) -> str:
        return validate_safe_url_or_media(value, allow_contact_schemes=True)


class ProfileLinkSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProfileLink
        fields = [
            "id",
            "venue_id",
            "platform",
            "label",
            "url",
            "sort_order",
            "is_active",
            "click_count",
            "created_at",
        ]
        read_only_fields = ["id", "venue_id", "click_count", "created_at"]

    def validate_url(self, value: str) -> str:
        cleaned = validate_safe_url_or_media(value, allow_contact_schemes=True)
        if not cleaned:
            raise serializers.ValidationError("Lien requis.")
        return cleaned


class ProfileGalleryItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProfileGalleryItem
        fields = [
            "id",
            "venue_id",
            "kind",
            "media_url",
            "thumb_url",
            "caption",
            "sort_order",
            "created_at",
        ]
        read_only_fields = ["id", "venue_id", "created_at"]

    def validate_media_url(self, value: str) -> str:
        cleaned = validate_safe_url_or_media(value)
        if not cleaned:
            raise serializers.ValidationError("Image ou vidéo requise.")
        return cleaned

    def validate_thumb_url(self, value: str) -> str:
        return validate_safe_url_or_media(value)


class ProfileOfferSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProfileOffer
        fields = [
            "id",
            "venue_id",
            "title",
            "description",
            "price",
            "image_url",
            "category",
            "cta_url",
            "sort_order",
            "is_available",
            "created_at",
        ]
        read_only_fields = ["id", "venue_id", "created_at"]

    def validate_image_url(self, value: str) -> str:
        return validate_safe_url_or_media(value)

    def validate_cta_url(self, value: str) -> str:
        return validate_safe_url_or_media(value, allow_contact_schemes=True)
