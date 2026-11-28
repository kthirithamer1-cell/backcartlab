from rest_framework import serializers

from apps.media_assets.serializers import MediaSerializer

from .models import (
    OpeningHour,
    SectionMedia,
    SiteSection,
    SiteSectionTranslation,
    VenueLink,
    VenueLocation,
    VenueWifi,
)


class SiteSectionTranslationSerializer(serializers.ModelSerializer):
    class Meta:
        model = SiteSectionTranslation
        fields = ["id", "lang", "title", "body"]
        read_only_fields = ["id"]


class SectionMediaSerializer(serializers.ModelSerializer):
    media = MediaSerializer(read_only=True)

    class Meta:
        model = SectionMedia
        fields = ["id", "media", "sort_order"]
        read_only_fields = ["id"]


class SiteSectionSerializer(serializers.ModelSerializer):
    translations = SiteSectionTranslationSerializer(many=True, read_only=True)
    media = SectionMediaSerializer(source="section_media", many=True, read_only=True)
    cover_media = MediaSerializer(read_only=True)

    class Meta:
        model = SiteSection
        fields = [
            "id",
            "venue_id",
            "type",
            "sort_order",
            "is_visible",
            "cover_media",
            "translations",
            "media",
        ]
        read_only_fields = ["id", "venue_id"]


class VenueLinkSerializer(serializers.ModelSerializer):
    class Meta:
        model = VenueLink
        fields = ["id", "venue_id", "kind", "url"]
        read_only_fields = ["id", "venue_id"]

    def validate_url(self, value: str) -> str:
        if not value.startswith(("http://", "https://")):
            raise serializers.ValidationError("URL must start with http:// or https://.")
        return value


class VenueLocationSerializer(serializers.ModelSerializer):
    class Meta:
        model = VenueLocation
        fields = ["venue_id", "address", "latitude", "longitude"]
        read_only_fields = ["venue_id"]


class OpeningHourSerializer(serializers.ModelSerializer):
    class Meta:
        model = OpeningHour
        fields = ["id", "venue_id", "weekday", "opens_at", "closes_at"]
        read_only_fields = ["id", "venue_id"]

    def validate_weekday(self, value: int) -> int:
        if not 0 <= value <= 6:
            raise serializers.ValidationError("weekday must be between 0 and 6.")
        return value


class VenueWifiSerializer(serializers.ModelSerializer):
    class Meta:
        model = VenueWifi
        fields = ["venue_id", "ssid", "password", "security", "is_enabled", "updated_at"]
        read_only_fields = ["venue_id", "updated_at"]
