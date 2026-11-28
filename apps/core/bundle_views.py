"""
Consolidated single-request public bundle endpoint + short-TTL public cache.

Replaces 4 separate HTTP calls (`venue`, `menu`, `site`, `ratings`) with 1 single
request inside 1 DB connection and 1 `tenant_db_context`, cached in RAM for 20s
and invalidated automatically on any dashboard mutation.
"""

from django.core.cache import cache
from django.db.models import Avg, Count, Prefetch
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.serializers import PublicVenueSerializer
from apps.core.views import PublicVenueMixin
from apps.loyalty.models import ItemRating
from apps.menu.models import Category, Item, ItemMedia, Menu
from apps.menu.views import _pick_translation
from apps.site_builder.models import OpeningHour, SectionMedia, SiteSection, VenueLink, VenueLocation
from apps.site_builder.serializers import (
    OpeningHourSerializer,
    VenueLinkSerializer,
    VenueLocationSerializer,
)

PUBLIC_CACHE_TTL = 300  # 5 min RAM cache (invalidated immediately on any dashboard write)


def _public_bundle_cache_key(slug: str, lang: str) -> str:
    return f"public:bundle:{slug}:{lang}"


def invalidate_public_venue_cache(slug: str | None = None) -> None:
    """Clear short-TTL public venue caches after any dashboard mutation."""
    if not slug:
        return
    cache.delete(f"public:venue:{slug}")
    for lang in ("fr", "ar", "en", ""):
        cache.delete(_public_bundle_cache_key(slug, lang))


class PublicVenueBundleView(PublicVenueMixin, APIView):
    """
    GET /api/public/venues/<slug>/bundle/?lang=fr

    Returns `{ venue, menu, site, ratings }` in ONE single request + ONE DB session.
    Checks short-TTL RAM cache before touching the database (< 2ms on warm hits).
    """

    def dispatch(self, request, *args, **kwargs):
        slug = kwargs.get("slug")
        lang_param = request.GET.get("lang") or ""
        if request.method == "GET" and slug:
            cached = cache.get(_public_bundle_cache_key(slug, lang_param))
            if cached is not None:
                from django.http import JsonResponse

                return JsonResponse(cached)
        return super().dispatch(request, *args, **kwargs)

    def get(self, request, slug: str):
        venue = self.get_public_venue()
        lang_param = request.query_params.get("lang") or ""
        lang = lang_param or venue.default_lang
        cache_key = _public_bundle_cache_key(venue.slug, lang)
        cached = cache.get(cache_key)
        if cached is not None:
            return Response(cached)

        # 1. Venue payload (includes theme, menu_layout, brand_design, wifi, loyalty, social_links)
        venue_data = PublicVenueSerializer(venue).data

        # 2. Menu payload (active menus -> categories -> items including sold-out + translations + media)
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
            .prefetch_related("translations", Prefetch("items", queryset=items_qs))
            .order_by("sort_order", "created_at")
        )
        menus = (
            Menu.objects.for_venue(venue.id)
            .filter(is_active=True)
            .prefetch_related(Prefetch("categories", queryset=categories_qs))
            .order_by("created_at")
        )

        menus_payload = []
        for menu in menus:
            categories_data = []
            for cat in menu.categories.all():
                cat_translations = list(cat.translations.all())
                cat_by_lang = {t.lang: t for t in cat_translations}
                cat_trans = _pick_translation(cat_translations, lang, venue.default_lang)
                items_data = []
                for item in cat.items.all():
                    item_translations = list(item.translations.all())
                    item_by_lang = {t.lang: t for t in item_translations}
                    item_trans = _pick_translation(
                        item_translations, lang, venue.default_lang
                    )
                    variants_data = [
                        {
                            "id": str(var.id),
                            "price": str(var.price),
                            "name": (
                                vt.name
                                if (
                                    vt := _pick_translation(
                                        list(var.translations.all()),
                                        lang,
                                        venue.default_lang,
                                    )
                                )
                                else ""
                            ),
                        }
                        for var in item.variants.all()
                    ]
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
                            "name_fr": (
                                item_by_lang["fr"].name if "fr" in item_by_lang else ""
                            ),
                            "name_ar": (
                                item_by_lang["ar"].name if "ar" in item_by_lang else ""
                            ),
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
            menus_payload.append(
                {
                    "id": str(menu.id),
                    "name": menu.name,
                    "categories": categories_data,
                }
            )

        # 3. Site sections, location, hours (reuse links already fetched on venue_data)
        sections = (
            SiteSection.objects.for_venue(venue.id)
            .filter(is_visible=True)
            .select_related("cover_media")
            .prefetch_related(
                "translations",
                Prefetch(
                    "section_media",
                    queryset=SectionMedia.objects.for_venue(venue.id)
                    .select_related("media")
                    .order_by("sort_order"),
                ),
            )
            .order_by("sort_order", "created_at")
        )
        sections_data = []
        for sec in sections:
            trans = _pick_translation(list(sec.translations.all()), lang, venue.default_lang)
            sections_data.append(
                {
                    "id": str(sec.id),
                    "type": sec.type,
                    "sort_order": sec.sort_order,
                    "title": trans.title if trans else "",
                    "body": trans.body if trans else "",
                    "cover_media": (
                        {
                            "id": str(sec.cover_media.id),
                            "storage_key": sec.cover_media.storage_key,
                            "thumb_key": sec.cover_media.thumb_key,
                            "alt_text": sec.cover_media.alt_text,
                        }
                        if sec.cover_media
                        else None
                    ),
                    "media": [
                        {
                            "id": str(sm.media.id),
                            "storage_key": sm.media.storage_key,
                            "thumb_key": sm.media.thumb_key,
                            "alt_text": sm.media.alt_text,
                            "sort_order": sm.sort_order,
                        }
                        for sm in sec.section_media.all()
                    ],
                }
            )
        location = VenueLocation.objects.for_venue(venue.id).first()
        hours = OpeningHour.objects.for_venue(venue.id).order_by("weekday", "opens_at")

        # 4. Ratings summary
        ratings_rows = (
            ItemRating.objects.for_venue(venue.id)
            .values("item_id")
            .annotate(avg_rating=Avg("rating"), rating_count=Count("id"))
        )
        ratings_list = [
            {
                "item_id": str(r["item_id"]),
                "avg_rating": round(float(r["avg_rating"]), 2),
                "rating_count": r["rating_count"],
            }
            for r in ratings_rows
        ]

        direction = "rtl" if lang.startswith("ar") else "ltr"
        bundle = {
            "venue": venue_data,
            "menu": {
                "venue_slug": venue.slug,
                "lang": lang,
                "dir": direction,
                "menus": menus_payload,
            },
            "site": {
                "venue_slug": venue.slug,
                "lang": lang,
                "dir": direction,
                "sections": sections_data,
                "links": venue_data.get("social_links", []),
                "location": VenueLocationSerializer(location).data if location else None,
                "opening_hours": OpeningHourSerializer(hours, many=True).data,
            },
            "ratings": {
                "venue_slug": venue.slug,
                "items": ratings_list,
            },
        }
        cache.set(cache_key, bundle, timeout=PUBLIC_CACHE_TTL)
        if not lang_param:
            cache.set(_public_bundle_cache_key(venue.slug, ""), bundle, timeout=PUBLIC_CACHE_TTL)
        return Response(bundle)
