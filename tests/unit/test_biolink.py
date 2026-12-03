"""Unit tests for the new `apps/biolink` digital business profile app."""

from apps.biolink.models import (
    BusinessProfile,
    ProfileEvent,
    ProfileGalleryItem,
    ProfileLink,
    ProfileOffer,
)
from apps.biolink.serializers import (
    BusinessProfileSerializer,
    ProfileGalleryItemSerializer,
    ProfileLinkSerializer,
    ProfileOfferSerializer,
)


def test_biolink_templates_and_tables():
    assert set(BusinessProfile.Template.values) == {
        "minimal",
        "modern",
        "creative",
        "professional",
        "aurora",
    }
    assert BusinessProfile._meta.db_table == "biolink_profiles"
    assert ProfileLink._meta.db_table == "biolink_links"
    assert ProfileGalleryItem._meta.db_table == "biolink_gallery"
    assert ProfileOffer._meta.db_table == "biolink_offers"
    assert ProfileEvent._meta.db_table == "biolink_events"


def test_business_profile_serializer_sanitizes_colors_and_blocks_unsafe_urls():
    ser = BusinessProfileSerializer(
        data={
            "display_name": "Café Riviera",
            "template": "modern",
            "primary_color": "#6E1122",
            "background_color": "#FAF5EE",
            "logo_url": "/media/venues/demo/logo.webp",
            "cta_url": "https://wa.me/21622123456",
        }
    )
    assert ser.is_valid(), ser.errors
    assert ser.fields["venue_id"].read_only is True

    bad_color = BusinessProfileSerializer(data={"primary_color": "red;drop"})
    assert not bad_color.is_valid()
    assert "primary_color" in bad_color.errors

    bad_url = BusinessProfileSerializer(data={"cta_url": "javascript:alert(1)"})
    assert not bad_url.is_valid()
    assert "cta_url" in bad_url.errors


def test_profile_link_gallery_and_offer_serializers_enforce_tenant_readonly():
    link_ser = ProfileLinkSerializer(
        data={
            "platform": "instagram",
            "label": "Notre Instagram",
            "url": "https://instagram.com/cafe-riviera",
        }
    )
    assert link_ser.is_valid(), link_ser.errors
    assert link_ser.fields["venue_id"].read_only is True
    assert link_ser.fields["click_count"].read_only is True

    gal_ser = ProfileGalleryItemSerializer(
        data={"kind": "image", "media_url": "/media/venues/demo/photo1.webp"}
    )
    assert gal_ser.is_valid(), gal_ser.errors
    assert gal_ser.fields["venue_id"].read_only is True

    offer_ser = ProfileOfferSerializer(
        data={"title": "Brunch Riviera", "price": "25.00"}
    )
    assert offer_ser.is_valid(), offer_ser.errors
    assert offer_ser.fields["venue_id"].read_only is True


def test_public_showcase_url_resolves():
    from django.urls import reverse

    assert reverse("public-showcase") == "/api/public/showcase/"
