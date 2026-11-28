from rest_framework import serializers

from .models import Media


class MediaSerializer(serializers.ModelSerializer):
    class Meta:
        model = Media
        fields = [
            "id",
            "venue_id",
            "kind",
            "storage_key",
            "thumb_key",
            "alt_text",
            "created_at",
        ]
        read_only_fields = ["id", "venue_id", "created_at"]

    def validate_storage_key(self, value: str) -> str:
        venue_id = self.context.get("venue_id")
        if venue_id and not value.startswith(f"venues/{venue_id}/"):
            raise serializers.ValidationError(
                "storage_key must be scoped under venues/<venue_id>/."
            )
        return value
