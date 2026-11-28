from rest_framework import serializers

from .models import EngagementEvent, Scan, Tag


class TagSerializer(serializers.ModelSerializer):
    class Meta:
        model = Tag
        fields = [
            "id",
            "venue_id",
            "code",
            "kind",
            "table_label",
            "open_section",
            "created_at",
        ]
        read_only_fields = ["id", "venue_id", "created_at"]


class ScanSerializer(serializers.ModelSerializer):
    class Meta:
        model = Scan
        fields = ["id", "venue_id", "tag_id", "source", "visitor_id", "scanned_at"]
        read_only_fields = ["id", "venue_id", "scanned_at"]


class EngagementEventSerializer(serializers.ModelSerializer):
    class Meta:
        model = EngagementEvent
        fields = [
            "id",
            "venue_id",
            "customer_id",
            "link_id",
            "section_id",
            "item_id",
            "kind",
            "created_at",
        ]
        read_only_fields = ["id", "venue_id", "created_at"]
