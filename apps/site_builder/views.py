from django.db.models import Prefetch
from rest_framework import generics, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.permissions import IsVenueMember, IsVenueOwner
from apps.core.views import PublicVenueMixin, TenantContextMixin
from apps.media_assets.models import Media
from apps.menu.views import _pick_translation

from .models import (
    OpeningHour,
    SectionMedia,
    SiteSection,
    SiteSectionTranslation,
    VenueLink,
    VenueLocation,
    VenueWifi,
)
from .serializers import (
    OpeningHourSerializer,
    SectionMediaSerializer,
    SiteSectionSerializer,
    SiteSectionTranslationSerializer,
    VenueLinkSerializer,
    VenueLocationSerializer,
    VenueWifiSerializer,
)


class PublicVenueSiteView(PublicVenueMixin, APIView):
    """
    GET /api/public/venues/<slug>/site/?lang=ar

    Returns the complete one-page venue site (visible sections, social/map links,
    location, and opening hours) in one fast payload.
    """

    def get(self, request, slug: str):
        venue = self.get_public_venue()
        lang = request.query_params.get("lang") or venue.default_lang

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
            trans = _pick_translation(
                list(sec.translations.all()), lang, venue.default_lang
            )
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

        links = VenueLink.objects.for_venue(venue.id).order_by("kind", "created_at")
        location = VenueLocation.objects.for_venue(venue.id).first()
        hours = OpeningHour.objects.for_venue(venue.id).order_by("weekday", "opens_at")

        return Response(
            {
                "venue_slug": venue.slug,
                "lang": lang,
                "dir": "rtl" if lang.startswith("ar") else "ltr",
                "sections": sections_data,
                "links": VenueLinkSerializer(links, many=True).data,
                "location": VenueLocationSerializer(location).data if location else None,
                "opening_hours": OpeningHourSerializer(hours, many=True).data,
            }
        )


class SiteSectionViewSet(TenantContextMixin, viewsets.ModelViewSet):
    queryset = SiteSection.objects.select_related("cover_media").prefetch_related(
        "translations", "section_media__media"
    )
    serializer_class = SiteSectionSerializer

    def get_permissions(self):
        if self.action in ("list", "retrieve"):
            return [IsVenueMember()]
        return [IsVenueOwner()]

    @action(detail=True, methods=["put"], url_path="translations")
    def upsert_translation(self, request, venue_id=None, pk=None):
        section = self.get_object()
        ser = SiteSectionTranslationSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        obj, _ = SiteSectionTranslation.objects.update_or_create(
            venue=self.venue,
            section=section,
            lang=ser.validated_data["lang"],
            defaults={
                "title": ser.validated_data.get("title", ""),
                "body": ser.validated_data.get("body", ""),
            },
        )
        return Response(SiteSectionTranslationSerializer(obj).data)

    @action(detail=True, methods=["post"], url_path="media")
    def attach_media(self, request, venue_id=None, pk=None):
        section = self.get_object()
        media_id = request.data.get("media_id")
        sort_order = int(request.data.get("sort_order", 0))
        media = Media.objects.for_venue(self.venue_id).filter(id=media_id).first()
        if media is None:
            raise serializers.ValidationError(
                {"media_id": "Media not found for this venue."}
            )
        obj, _ = SectionMedia.objects.update_or_create(
            venue=self.venue,
            section=section,
            media=media,
            defaults={"sort_order": sort_order},
        )
        return Response(
            SectionMediaSerializer(obj).data,
            status=status.HTTP_201_CREATED,
        )


class VenueLinkViewSet(TenantContextMixin, viewsets.ModelViewSet):
    queryset = VenueLink.objects.order_by("kind", "created_at")
    serializer_class = VenueLinkSerializer

    def get_permissions(self):
        if self.action in ("list", "retrieve"):
            return [IsVenueMember()]
        return [IsVenueOwner()]


class VenueLocationView(TenantContextMixin, generics.RetrieveUpdateAPIView):
    serializer_class = VenueLocationSerializer

    def get_permissions(self):
        if self.request.method in ("PUT", "PATCH"):
            return [IsVenueOwner()]
        return [IsVenueMember()]

    def get_object(self):
        obj, _ = VenueLocation.objects.get_or_create(venue=self.venue)
        return obj


class OpeningHourViewSet(TenantContextMixin, viewsets.ModelViewSet):
    queryset = OpeningHour.objects.order_by("weekday", "opens_at")
    serializer_class = OpeningHourSerializer

    def get_permissions(self):
        if self.action in ("list", "retrieve"):
            return [IsVenueMember()]
        return [IsVenueOwner()]


class VenueWifiView(TenantContextMixin, generics.RetrieveUpdateAPIView):
    """GET/PUT /api/venues/<venue_id>/wifi/ — Guest Wi-Fi configuration."""

    serializer_class = VenueWifiSerializer

    def get_permissions(self):
        if self.request.method in ("PUT", "PATCH"):
            return [IsVenueOwner()]
        return [IsVenueMember()]

    def get_object(self):
        obj, _ = VenueWifi.objects.get_or_create(venue=self.venue)
        return obj
