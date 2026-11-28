"""Layer 1 Unit Tests: Multi-tenant slug validation & translation fallback logic."""

from types import SimpleNamespace

import pytest
from django.core.exceptions import ValidationError

from apps.core.tenancy import RESERVED_SLUGS, validate_venue_slug
from apps.menu.views import _pick_translation

pytestmark = pytest.mark.unit


@pytest.mark.parametrize("slug", sorted(RESERVED_SLUGS))
def test_reserved_slugs_are_rejected(slug):
    with pytest.raises(ValidationError, match="reserved"):
        validate_venue_slug(slug)


@pytest.mark.parametrize(
    "bad_slug",
    [
        "a",  # too short
        "ab",  # too short (regex requires >=3 chars)
        "-cafe",  # leading hyphen
        "cafe-",  # trailing hyphen
        "CafeAtlas",  # uppercase
        "cafe_atlas",  # underscore
        "cafe atlas",  # space
        "a" * 51,  # too long
    ],
)
def test_invalid_slug_formats_are_rejected(bad_slug):
    with pytest.raises(ValidationError):
        validate_venue_slug(bad_slug)


@pytest.mark.parametrize("good_slug", ["abc", "cafe-atlas", "bistro-2026", "marrakech-roastery"])
def test_valid_slugs_pass(good_slug):
    validate_venue_slug(good_slug)


def test_pick_translation_prefers_requested_lang():
    ar = SimpleNamespace(lang="ar", name="قهوة")
    fr = SimpleNamespace(lang="fr", name="Café")
    en = SimpleNamespace(lang="en", name="Coffee")
    assert _pick_translation([ar, fr, en], preferred_lang="fr", fallback_lang="ar") is fr


def test_pick_translation_falls_back_to_venue_default_lang():
    ar = SimpleNamespace(lang="ar", name="قهوة")
    fr = SimpleNamespace(lang="fr", name="Café")
    assert _pick_translation([ar, fr], preferred_lang="es", fallback_lang="ar") is ar


def test_pick_translation_falls_back_to_first_available():
    fr = SimpleNamespace(lang="fr", name="Café")
    assert _pick_translation([fr], preferred_lang="en", fallback_lang="ar") is fr
    assert _pick_translation([], preferred_lang="en", fallback_lang="ar") is None
