from rest_framework import serializers

from apps.media_assets.serializers import MediaSerializer

from .models import (
    Category,
    CategoryTranslation,
    Item,
    ItemMedia,
    ItemTranslation,
    ItemVariant,
    ItemVariantTranslation,
    Menu,
)


class CategoryTranslationSerializer(serializers.ModelSerializer):
    class Meta:
        model = CategoryTranslation
        fields = ["id", "lang", "name"]
        read_only_fields = ["id"]


class ItemTranslationSerializer(serializers.ModelSerializer):
    class Meta:
        model = ItemTranslation
        fields = ["id", "lang", "name", "description", "ingredients"]
        read_only_fields = ["id"]


class ItemVariantTranslationSerializer(serializers.ModelSerializer):
    class Meta:
        model = ItemVariantTranslation
        fields = ["id", "lang", "name"]
        read_only_fields = ["id"]


class ItemVariantSerializer(serializers.ModelSerializer):
    translations = ItemVariantTranslationSerializer(many=True, read_only=True)

    class Meta:
        model = ItemVariant
        fields = ["id", "venue_id", "item_id", "price", "translations"]
        read_only_fields = ["id", "venue_id", "item_id"]


class ItemMediaSerializer(serializers.ModelSerializer):
    media = MediaSerializer(read_only=True)

    class Meta:
        model = ItemMedia
        fields = ["id", "media", "is_primary"]
        read_only_fields = ["id"]


class ItemSerializer(serializers.ModelSerializer):
    translations = ItemTranslationSerializer(many=True, read_only=True)
    variants = ItemVariantSerializer(many=True, read_only=True)
    media = ItemMediaSerializer(source="item_media", many=True, read_only=True)

    class Meta:
        model = Item
        fields = [
            "id",
            "venue_id",
            "category_id",
            "price",
            "is_available",
            "is_featured",
            "labels",
            "translations",
            "variants",
            "media",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "venue_id", "created_at", "updated_at"]


class CategorySerializer(serializers.ModelSerializer):
    translations = CategoryTranslationSerializer(many=True, read_only=True)
    items = ItemSerializer(many=True, read_only=True)

    class Meta:
        model = Category
        fields = [
            "id",
            "venue_id",
            "menu_id",
            "sort_order",
            "translations",
            "items",
        ]
        read_only_fields = ["id", "venue_id"]


class MenuSerializer(serializers.ModelSerializer):
    categories = CategorySerializer(many=True, read_only=True)

    class Meta:
        model = Menu
        fields = ["id", "venue_id", "name", "is_active", "categories", "created_at"]
        read_only_fields = ["id", "venue_id", "created_at"]
