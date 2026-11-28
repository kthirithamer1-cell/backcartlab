from django.db.models import Prefetch
from rest_framework import serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.permissions import IsVenueMember, IsVenueOwner
from apps.core.views import PublicVenueMixin, TenantContextMixin
from apps.media_assets.models import Media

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
from .serializers import (
    CategorySerializer,
    CategoryTranslationSerializer,
    ItemMediaSerializer,
    ItemSerializer,
    ItemTranslationSerializer,
    ItemVariantSerializer,
    ItemVariantTranslationSerializer,
    MenuSerializer,
)


def _pick_translation(translations, preferred_lang: str, fallback_lang: str):
    """Resolve requested lang -> venue.default_lang -> any available translation."""
    by_lang = {t.lang: t for t in translations}
    if preferred_lang in by_lang:
        return by_lang[preferred_lang]
    if fallback_lang in by_lang:
        return by_lang[fallback_lang]
    return translations[0] if translations else None


class PublicVenueMenuView(PublicVenueMixin, APIView):
    """
    GET /api/public/venues/<slug>/menu/?lang=ar

    Optimized single-prefetch public menu endpoint for slow phones & Next.js ISR.
    Returns active menus, ordered categories, and available items with resolved
    translations (requested lang -> venue.default_lang -> first available).
    """

    def get(self, request, slug: str):
        venue = self.get_public_venue()
        lang = request.query_params.get("lang") or venue.default_lang

        items_qs = (
            Item.objects.for_venue(venue.id)
            .prefetch_related(
                "translations",
                "variants__translations",
                Prefetch(
                    "item_media",
                    queryset=ItemMedia.objects.for_venue(venue.id)
                    .select_related("media")
                    .order_by("-is_primary", "created_at"),
                ),
            )
            .order_by("-is_available", "-is_featured", "created_at")
        )
        categories_qs = (
            Category.objects.for_venue(venue.id)
            .prefetch_related(
                "translations",
                Prefetch("items", queryset=items_qs),
            )
            .order_by("sort_order", "created_at")
        )
        menus = (
            Menu.objects.for_venue(venue.id)
            .filter(is_active=True)
            .prefetch_related(Prefetch("categories", queryset=categories_qs))
            .order_by("created_at")
        )

        payload = []
        for menu in menus:
            categories_data = []
            for cat in menu.categories.all():
                cat_translations = list(cat.translations.all())
                cat_by_lang = {t.lang: t for t in cat_translations}
                cat_trans = _pick_translation(
                    cat_translations, lang, venue.default_lang
                )
                items_data = []
                for item in cat.items.all():
                    item_translations = list(item.translations.all())
                    item_by_lang = {t.lang: t for t in item_translations}
                    item_trans = _pick_translation(
                        item_translations, lang, venue.default_lang
                    )
                    variants_data = []
                    for var in item.variants.all():
                        var_trans = _pick_translation(
                            list(var.translations.all()), lang, venue.default_lang
                        )
                        variants_data.append(
                            {
                                "id": str(var.id),
                                "price": str(var.price),
                                "name": var_trans.name if var_trans else "",
                            }
                        )
                    media_data = [
                        {
                            "id": str(im.media.id),
                            "kind": im.media.kind,
                            "storage_key": im.media.storage_key,
                            "thumb_key": im.media.thumb_key,
                            "alt_text": im.media.alt_text,
                            "is_primary": im.is_primary,
                        }
                        for im in item.item_media.all()
                    ]
                    items_data.append(
                        {
                            "id": str(item.id),
                            "price": str(item.price),
                            "is_available": item.is_available,
                            "is_featured": item.is_featured,
                            "labels": item.labels,
                            "name": item_trans.name if item_trans else "",
                            "name_fr": item_by_lang["fr"].name if "fr" in item_by_lang else "",
                            "name_ar": item_by_lang["ar"].name if "ar" in item_by_lang else "",
                            "description": item_trans.description if item_trans else "",
                            "ingredients": item_trans.ingredients if item_trans else "",
                            "variants": variants_data,
                            "media": media_data,
                        }
                    )
                categories_data.append(
                    {
                        "id": str(cat.id),
                        "sort_order": cat.sort_order,
                        "name": cat_trans.name if cat_trans else "",
                        "name_fr": cat_by_lang["fr"].name if "fr" in cat_by_lang else "",
                        "name_ar": cat_by_lang["ar"].name if "ar" in cat_by_lang else "",
                        "items": items_data,
                    }
                )
            payload.append(
                {
                    "id": str(menu.id),
                    "name": menu.name,
                    "categories": categories_data,
                }
            )

        return Response(
            {
                "venue_slug": venue.slug,
                "lang": lang,
                "dir": "rtl" if lang.startswith("ar") else "ltr",
                "menus": payload,
            }
        )


class MenuViewSet(TenantContextMixin, viewsets.ModelViewSet):
    queryset = Menu.objects.prefetch_related(
        "categories__translations",
        "categories__items__translations",
        "categories__items__variants__translations",
        "categories__items__item_media__media",
    ).order_by("created_at")
    serializer_class = MenuSerializer

    def get_permissions(self):
        if self.action in ("list", "retrieve"):
            return [IsVenueMember()]
        return [IsVenueOwner()]


class CategoryViewSet(TenantContextMixin, viewsets.ModelViewSet):
    queryset = Category.objects.prefetch_related("translations", "items").order_by(
        "sort_order", "created_at"
    )
    serializer_class = CategorySerializer

    def get_permissions(self):
        if self.action in ("list", "retrieve"):
            return [IsVenueMember()]
        return [IsVenueOwner()]

    def perform_create(self, serializer):
        menu_id = self.request.data.get("menu_id")
        menu = Menu.objects.for_venue(self.venue_id).filter(id=menu_id).first()
        if menu is None:
            raise serializers.ValidationError(
                {"menu_id": "Menu not found for this venue."}
            )
        serializer.save(venue=self.venue, menu=menu)

    @action(detail=True, methods=["put"], url_path="translations")
    def upsert_translation(self, request, venue_id=None, pk=None):
        category = self.get_object()
        ser = CategoryTranslationSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        obj, _ = CategoryTranslation.objects.update_or_create(
            venue=self.venue,
            category=category,
            lang=ser.validated_data["lang"],
            defaults={"name": ser.validated_data["name"]},
        )
        return Response(CategoryTranslationSerializer(obj).data)


class ItemViewSet(TenantContextMixin, viewsets.ModelViewSet):
    queryset = Item.objects.prefetch_related(
        "translations", "variants__translations", "item_media__media"
    ).order_by("-is_featured", "created_at")
    serializer_class = ItemSerializer

    def get_permissions(self):
        # Staff can view items and toggle availability (e.g. out-of-stock during rush hour)
        if self.action in ("list", "retrieve", "toggle_availability"):
            return [IsVenueMember()]
        return [IsVenueOwner()]

    def perform_create(self, serializer):
        category_id = self.request.data.get("category_id")
        category = (
            Category.objects.for_venue(self.venue_id).filter(id=category_id).first()
        )
        if category is None:
            raise serializers.ValidationError(
                {"category_id": "Category not found for this venue."}
            )
        serializer.save(venue=self.venue, category=category)

    @action(detail=True, methods=["post"], url_path="toggle-availability")
    def toggle_availability(self, request, venue_id=None, pk=None):
        item = self.get_object()
        item.is_available = not item.is_available
        item.save(update_fields=["is_available", "updated_at"])
        return Response({"id": str(item.id), "is_available": item.is_available})

    @action(detail=True, methods=["put"], url_path="translations")
    def upsert_translation(self, request, venue_id=None, pk=None):
        item = self.get_object()
        ser = ItemTranslationSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        obj, _ = ItemTranslation.objects.update_or_create(
            venue=self.venue,
            item=item,
            lang=ser.validated_data["lang"],
            defaults={
                "name": ser.validated_data["name"],
                "description": ser.validated_data.get("description", ""),
                "ingredients": ser.validated_data.get("ingredients", ""),
            },
        )
        return Response(ItemTranslationSerializer(obj).data)

    @action(detail=True, methods=["post"], url_path="media")
    def attach_media(self, request, venue_id=None, pk=None):
        item = self.get_object()
        media_id = request.data.get("media_id")
        is_primary = bool(request.data.get("is_primary", False))
        media = Media.objects.for_venue(self.venue_id).filter(id=media_id).first()
        if media is None:
            raise serializers.ValidationError(
                {"media_id": "Media not found for this venue."}
            )
        if is_primary:
            ItemMedia.objects.for_venue(self.venue_id).filter(item=item).update(
                is_primary=False
            )
        obj, _ = ItemMedia.objects.update_or_create(
            venue=self.venue,
            item=item,
            media=media,
            defaults={"is_primary": is_primary},
        )
        return Response(
            ItemMediaSerializer(obj).data,
            status=status.HTTP_201_CREATED,
        )

    @action(detail=True, methods=["post"], url_path="photo-url")
    def attach_photo_url(self, request, venue_id=None, pk=None):
        """Attach an external HTTPS photo URL (e.g. Wikimedia Commons) as primary dish photo."""
        item = self.get_object()
        url = str(request.data.get("url") or "").strip()
        if not (url.startswith("https://") or url.startswith("http://")) or len(url) > 500:
            raise serializers.ValidationError(
                {"url": "Provide a valid http(s) image URL (max 500 chars)."}
            )
        media = Media.objects.create(
            venue=self.venue,
            kind=Media.Kind.IMAGE,
            storage_key=url,
            thumb_key=url,
        )
        ItemMedia.objects.for_venue(self.venue_id).filter(item=item).update(
            is_primary=False
        )
        obj = ItemMedia.objects.create(
            venue=self.venue,
            item=item,
            media=media,
            is_primary=True,
        )
        return Response(
            {"id": str(obj.id), "media_id": str(media.id), "url": url},
            status=status.HTTP_201_CREATED,
        )


class ItemVariantViewSet(TenantContextMixin, viewsets.ModelViewSet):
    queryset = ItemVariant.objects.prefetch_related("translations").order_by("price")
    serializer_class = ItemVariantSerializer

    def get_permissions(self):
        if self.action in ("list", "retrieve"):
            return [IsVenueMember()]
        return [IsVenueOwner()]

    def perform_create(self, serializer):
        item_id = self.request.data.get("item_id")
        item = Item.objects.for_venue(self.venue_id).filter(id=item_id).first()
        if item is None:
            raise serializers.ValidationError(
                {"item_id": "Item not found for this venue."}
            )
        serializer.save(venue=self.venue, item=item)

    @action(detail=True, methods=["put"], url_path="translations")
    def upsert_translation(self, request, venue_id=None, pk=None):
        variant = self.get_object()
        ser = ItemVariantTranslationSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        obj, _ = ItemVariantTranslation.objects.update_or_create(
            venue=self.venue,
            variant=variant,
            lang=ser.validated_data["lang"],
            defaults={"name": ser.validated_data["name"]},
        )
        return Response(ItemVariantTranslationSerializer(obj).data)
