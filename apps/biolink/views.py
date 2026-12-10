"""
Biolink (Digital Business Profile) APIs:
- Owner CRUD (profile, social links, gallery, products/services, analytics)
- Fast cached public endpoint GET /api/public/p/<slug>/
- Public visitor & click tracking POST /api/public/p/<slug>/track/
"""

from datetime import timedelta

from django.core.cache import cache
from django.db.models import Count, F
from django.http import JsonResponse
from django.utils import timezone
from rest_framework import generics, serializers, status, viewsets
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.models import Venue
from apps.core.permissions import IsVenueMember, IsVenueOwner
from apps.core.tenancy import tenant_db_context
from apps.core.views import PublicVenueMixin, TenantContextMixin
from apps.loyalty.models import LoyaltyProgram, LoyaltyRewardTier
from apps.menu.models import Item, Menu

from .models import (
    BusinessProfile,
    ProfileEvent,
    ProfileGalleryItem,
    ProfileLink,
    ProfileOffer,
)
from .serializers import (
    BusinessProfileSerializer,
    ProfileGalleryItemSerializer,
    ProfileLinkSerializer,
    ProfileOfferSerializer,
)

PROFILE_CACHE_TTL = 300


def _profile_cache_key(slug: str) -> str:
    return f"public:biolink:{slug}"


def invalidate_public_profile_cache(slug: str | None) -> None:
    if slug:
        cache.delete(_profile_cache_key(slug))


def get_or_create_profile(venue) -> BusinessProfile:
    profile, _ = BusinessProfile.objects.get_or_create(
        venue=venue,
        defaults={
            "display_name": venue.name,
            "tagline": "Bienvenue sur notre page officielle",
        },
    )
    return profile


class BusinessProfileView(TenantContextMixin, generics.RetrieveUpdateAPIView):
    """GET/PUT/PATCH /api/venues/<venue_id>/profile/"""

    serializer_class = BusinessProfileSerializer

    def get_permissions(self):
        if self.request.method in ("PUT", "PATCH"):
            return [IsVenueOwner()]
        return [IsVenueMember()]

    def get_object(self):
        return get_or_create_profile(self.venue)

    def perform_update(self, serializer):
        serializer.save()
        invalidate_public_profile_cache(self.venue.slug)


class _OwnerWriteBiolinkViewSet(TenantContextMixin, viewsets.ModelViewSet):
    def get_permissions(self):
        if self.action in ("list", "retrieve"):
            return [IsVenueMember()]
        return [IsVenueOwner()]

    def perform_create(self, serializer):
        serializer.save(venue=self.venue)
        invalidate_public_profile_cache(self.venue.slug)

    def perform_update(self, serializer):
        serializer.save()
        invalidate_public_profile_cache(self.venue.slug)

    def perform_destroy(self, instance):
        super().perform_destroy(instance)
        invalidate_public_profile_cache(self.venue.slug)


class ProfileLinkViewSet(_OwnerWriteBiolinkViewSet):
    queryset = ProfileLink.objects.order_by("sort_order", "created_at")
    serializer_class = ProfileLinkSerializer


class ProfileGalleryViewSet(_OwnerWriteBiolinkViewSet):
    queryset = ProfileGalleryItem.objects.order_by("sort_order", "created_at")
    serializer_class = ProfileGalleryItemSerializer


class ProfileOfferViewSet(_OwnerWriteBiolinkViewSet):
    queryset = ProfileOffer.objects.order_by("sort_order", "created_at")
    serializer_class = ProfileOfferSerializer


class ProfileAnalyticsView(TenantContextMixin, APIView):
    """GET /api/venues/<venue_id>/profile-analytics/?days=30"""

    permission_classes = [IsVenueMember]

    def get(self, request, venue_id=None):
        try:
            days = max(1, min(int(request.query_params.get("days", 30)), 365))
        except (TypeError, ValueError):
            days = 30

        since = timezone.now() - timedelta(days=days)
        events = ProfileEvent.objects.for_venue(self.venue_id).filter(
            created_at__gte=since
        )

        views_count = events.filter(kind=ProfileEvent.Kind.PAGE_VIEW).count()
        link_clicks = events.filter(kind=ProfileEvent.Kind.LINK_CLICK).count()
        cta_clicks = events.filter(kind=ProfileEvent.Kind.CTA_CLICK).count()
        offer_clicks = events.filter(kind=ProfileEvent.Kind.OFFER_CLICK).count()
        total_clicks = link_clicks + cta_clicks + offer_clicks

        top_links = list(
            ProfileLink.objects.for_venue(self.venue_id)
            .order_by("-click_count", "sort_order")
            .values("id", "platform", "label", "click_count")[:8]
        )
        for row in top_links:
            row["id"] = str(row["id"])

        sources = list(
            events.filter(kind=ProfileEvent.Kind.PAGE_VIEW)
            .values("source")
            .annotate(count=Count("id"))
            .order_by("-count")[:6]
        )

        return Response(
            {
                "days": days,
                "views": views_count,
                "total_clicks": total_clicks,
                "link_clicks": link_clicks,
                "cta_clicks": cta_clicks,
                "offer_clicks": offer_clicks,
                "top_links": top_links,
                "sources": sources,
            }
        )


class PublicProfileDetailView(PublicVenueMixin, APIView):
    """GET /api/public/p/<slug>/ — Single consolidated cached payload for /p/<slug>."""

    def dispatch(self, request, *args, **kwargs):
        slug = kwargs.get("slug")
        if request.method == "GET" and slug:
            cached = cache.get(_profile_cache_key(slug))
            if cached is not None:
                return JsonResponse(cached)
        return super().dispatch(request, *args, **kwargs)

    def get(self, request, slug: str):
        venue = self.get_public_venue()
        profile = get_or_create_profile(venue)
        links = ProfileLink.objects.for_venue(venue.id).filter(is_active=True)
        gallery = ProfileGalleryItem.objects.for_venue(venue.id)
        offers = ProfileOffer.objects.for_venue(venue.id).filter(is_available=True)
        program = LoyaltyProgram.objects.filter(venue=venue).first()
        tiers = list(
            LoyaltyRewardTier.objects.for_venue(venue.id)
            .filter(is_active=True)
            .order_by("points_cost", "sort_order", "created_at")
            .values("id", "title_fr", "title_ar", "points_cost")
        )
        for tier in tiers:
            tier["id"] = str(tier["id"])

        loyalty_payload = (
            {
                "is_active": program.is_active,
                "mode": program.mode,
                "stamps_required": program.stamps_required,
                "reward_text": program.reward_text,
                "points_per_visit": program.points_per_visit,
                "points_per_purchase": program.points_per_purchase,
                "points_per_referral": program.points_per_referral,
                "points_per_follow": program.points_per_follow,
                "points_per_google_review": program.points_per_google_review,
                "tiers": tiers,
            }
            if program
            else {
                "is_active": True,
                "mode": LoyaltyProgram.Mode.POINTS,
                "stamps_required": 10,
                "reward_text": "Cadeau fidélité offert",
                "points_per_visit": 10,
                "points_per_purchase": 25,
                "points_per_referral": 30,
                "points_per_follow": 10,
                "points_per_google_review": 15,
                "tiers": tiers,
            }
        )

        payload = {
            "profile": BusinessProfileSerializer(profile).data,
            "links": ProfileLinkSerializer(links, many=True).data,
            "gallery": ProfileGalleryItemSerializer(gallery, many=True).data,
            "offers": ProfileOfferSerializer(offers, many=True).data,
            "loyalty": loyalty_payload,
        }
        cache.set(_profile_cache_key(slug), payload, timeout=PROFILE_CACHE_TTL)
        return Response(payload)


class PublicProfileTrackView(PublicVenueMixin, APIView):
    """POST /api/public/p/<slug>/track/ — Lightweight visitor & click analytics."""

    def post(self, request, slug: str):
        venue = self.get_public_venue()
        kind = str(request.data.get("kind") or "page_view").strip()
        if kind not in ProfileEvent.Kind.values:
            raise serializers.ValidationError({"kind": "Type d'événement invalide."})

        source = str(request.data.get("source") or "direct").strip().lower()[:32] or "direct"
        link_id = request.data.get("link_id")

        valid_link = None
        if link_id:
            valid_link = (
                ProfileLink.objects.for_venue(venue.id).filter(id=link_id).first()
            )
            if valid_link is None:
                raise serializers.ValidationError({"link_id": "Lien introuvable."})

        ProfileEvent.objects.create(
            venue=venue,
            kind=kind,
            link=valid_link,
            source=source,
        )
        if valid_link is not None and kind == ProfileEvent.Kind.LINK_CLICK:
            ProfileLink.objects.for_venue(venue.id).filter(id=valid_link.id).update(
                click_count=F("click_count") + 1
            )

        return Response({"ok": True}, status=status.HTTP_201_CREATED)


SHOWCASE_CACHE_KEY = "public:landing:showcase:v1"


class PublicShowcaseView(APIView):
    """
    GET /api/public/showcase/
    Returns up to 1 active business mini-site, 1 active restaurant menu, and 1 loyalty
    showcase from existing active venues (strictly inside `tenant_db_context`).
    """

    permission_classes = [AllowAny]
    authentication_classes: list = []

    def get(self, request):
        cached = cache.get(SHOWCASE_CACHE_KEY)
        if cached is not None:
            return Response(cached)

        minisites = []
        menus = []
        loyalty_pick = None

        business_venues = list(
            Venue.objects.filter(
                status=Venue.Status.ACTIVE,
                business_type=Venue.BusinessType.BUSINESS,
            ).order_by("-updated_at")[:6]
        )

        for venue in business_venues:
            with tenant_db_context(venue.id):
                profile = BusinessProfile.objects.filter(venue=venue).first()
                if profile is None:
                    continue
                links = list(
                    ProfileLink.objects.for_venue(venue.id).filter(is_active=True)[:4]
                )
                offers = list(
                    ProfileOffer.objects.for_venue(venue.id).filter(is_available=True)[:3]
                )
                tiers = list(
                    LoyaltyRewardTier.objects.for_venue(venue.id)
                    .filter(is_active=True)
                    .order_by("points_cost", "sort_order")[:3]
                    .values("id", "title_fr", "points_cost")
                )
                for t in tiers:
                    t["id"] = str(t["id"])
                program = LoyaltyProgram.objects.filter(venue=venue).first()

                prof_data = BusinessProfileSerializer(profile).data
                # Scrub direct contact fields for public landing showcase
                prof_data["email"] = ""
                prof_data["phone"] = ""

                score = len(links) + len(offers) + (1 if profile.logo_url else 0)
                minisites.append(
                    (
                        score,
                        {
                            "slug": venue.slug,
                            "name": venue.name,
                            "profile": prof_data,
                            "links": ProfileLinkSerializer(links, many=True).data,
                            "offers": ProfileOfferSerializer(offers, many=True).data,
                            "loyalty": {
                                "is_active": program.is_active if program else True,
                                "mode": program.mode if program else "points",
                                "stamps_required": program.stamps_required if program else 8,
                                "reward_text": program.reward_text if program else "Cadeau fidélité",
                                "points_per_visit": program.points_per_visit if program else 10,
                                "points_per_purchase": program.points_per_purchase if program else 25,
                                "points_per_referral": program.points_per_referral if program else 40,
                                "tiers": tiers,
                            },
                        },
                    )
                )
                if loyalty_pick is None and (tiers or (program and program.is_active)):
                    loyalty_pick = minisites[-1][1]

        minisites.sort(key=lambda row: row[0], reverse=True)

        restaurant_venues = list(
            Venue.objects.filter(
                status=Venue.Status.ACTIVE,
                business_type=Venue.BusinessType.RESTAURANT,
            ).order_by("-updated_at")[:6]
        )

        for venue in restaurant_venues:
            with tenant_db_context(venue.id):
                active_menu = (
                    Menu.objects.for_venue(venue.id)
                    .filter(is_active=True)
                    .order_by("created_at")
                    .first()
                )
                if active_menu is None:
                    continue
                items_qs = (
                    Item.objects.for_venue(venue.id)
                    .filter(category__menu=active_menu, is_available=True)
                    .prefetch_related("translations", "item_media__media")
                    .order_by("-is_featured", "created_at")[:4]
                )
                item_cards = []
                for item in items_qs:
                    trans_list = list(item.translations.all())
                    by_lang = {t.lang: t for t in trans_list}
                    picked = (
                        by_lang.get("fr")
                        or by_lang.get(venue.default_lang)
                        or (trans_list[0] if trans_list else None)
                    )
                    if not picked:
                        continue
                    im = next(iter(item.item_media.all()), None)
                    img_key = ""
                    if im and im.media:
                        img_key = im.media.thumb_key or im.media.storage_key or ""
                    item_cards.append(
                        {
                            "id": str(item.id),
                            "name": picked.name,
                            "price": str(item.price),
                            "image_url": img_key,
                        }
                    )
                if not item_cards:
                    continue
                tiers = list(
                    LoyaltyRewardTier.objects.for_venue(venue.id)
                    .filter(is_active=True)
                    .order_by("points_cost", "sort_order")[:3]
                    .values("id", "title_fr", "points_cost")
                )
                for t in tiers:
                    t["id"] = str(t["id"])
                program = LoyaltyProgram.objects.filter(venue=venue).first()
                menus.append(
                    (
                        len(item_cards),
                        {
                            "slug": venue.slug,
                            "name": venue.name,
                            "menu_name": active_menu.name,
                            "items": item_cards,
                            "loyalty": {
                                "is_active": program.is_active if program else True,
                                "mode": program.mode if program else "points",
                                "stamps_required": program.stamps_required if program else 10,
                                "reward_text": program.reward_text if program else "1 café offert",
                                "points_per_visit": program.points_per_visit if program else 5,
                                "points_per_purchase": program.points_per_purchase if program else 20,
                                "points_per_referral": program.points_per_referral if program else 30,
                                "tiers": tiers,
                            },
                        },
                    )
                )

        menus.sort(key=lambda row: row[0], reverse=True)

        payload = {
            "minisite": minisites[0][1] if minisites else None,
            "menu": menus[0][1] if menus else None,
            "loyalty": loyalty_pick or (menus[0][1] if menus else None),
        }
        cache.set(SHOWCASE_CACHE_KEY, payload, timeout=PROFILE_CACHE_TTL)
        return Response(payload)
