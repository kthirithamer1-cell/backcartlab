"""Layer 1 Unit Tests: Serializer security & validation guards (no DB required)."""

import uuid

import pytest

from apps.loyalty.serializers import ItemRatingSerializer, VisitSerializer
from apps.media_assets.serializers import MediaSerializer
from apps.orders.serializers import OrderItemInputSerializer
from apps.site_builder.serializers import OpeningHourSerializer, VenueLinkSerializer

pytestmark = pytest.mark.unit


def test_media_serializer_rejects_foreign_venue_storage_prefix():
    venue_a_id = uuid.uuid4()
    venue_b_id = uuid.uuid4()
    ser = MediaSerializer(
        data={
            "kind": "image",
            "storage_key": f"venues/{venue_b_id}/photo/main.webp",
            "thumb_key": f"venues/{venue_b_id}/photo/thumb.webp",
        },
        context={"venue_id": venue_a_id},
    )
    assert not ser.is_valid()
    assert "storage_key" in ser.errors


def test_media_serializer_accepts_own_venue_storage_prefix():
    venue_a_id = uuid.uuid4()
    ser = MediaSerializer(
        data={
            "kind": "image",
            "storage_key": f"venues/{venue_a_id}/photo/main.webp",
            "thumb_key": f"venues/{venue_a_id}/photo/thumb.webp",
        },
        context={"venue_id": venue_a_id},
    )
    assert ser.is_valid(), ser.errors


@pytest.mark.parametrize(
    "malicious_url",
    [
        "javascript:alert(1)",
        "data:text/html,<script>alert(1)</script>",
        "ftp://example.com/menu",
    ],
)
def test_venue_link_serializer_blocks_non_http_xss_urls(malicious_url):
    ser = VenueLinkSerializer(data={"kind": "instagram", "url": malicious_url})
    assert not ser.is_valid()
    assert "url" in ser.errors


def test_venue_link_serializer_accepts_https():
    ser = VenueLinkSerializer(
        data={"kind": "instagram", "url": "https://instagram.com/cafe_atlas"}
    )
    assert ser.is_valid(), ser.errors


@pytest.mark.parametrize("bad_weekday", [-1, 7, 99])
def test_opening_hour_serializer_rejects_out_of_range_weekday(bad_weekday):
    ser = OpeningHourSerializer(
        data={"weekday": bad_weekday, "opens_at": "08:00:00", "closes_at": "22:00:00"}
    )
    assert not ser.is_valid()
    assert "weekday" in ser.errors


@pytest.mark.parametrize("bad_rating", [0, 6, -3])
def test_item_rating_serializer_rejects_out_of_range_rating(bad_rating):
    ser = ItemRatingSerializer(data={"rating": bad_rating})
    assert not ser.is_valid()
    assert "rating" in ser.errors


def test_visit_serializer_marks_status_and_confirmed_by_read_only():
    ser = VisitSerializer()
    assert ser.fields["status"].read_only is True
    assert ser.fields["confirmed_by_id"].read_only is True
    assert ser.fields["venue_id"].read_only is True


def test_order_item_input_serializer_ignores_client_supplied_price():
    ser = OrderItemInputSerializer(
        data={
            "item_id": str(uuid.uuid4()),
            "quantity": 2,
            "unit_price": "0.00",
            "total": "0.00",
        }
    )
    assert ser.is_valid(), ser.errors
    assert "unit_price" not in ser.validated_data
    assert "total" not in ser.validated_data
