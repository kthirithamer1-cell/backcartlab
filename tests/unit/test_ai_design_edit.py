"""Unit tests for low-token AI & 0-token preset website design editor."""

import uuid

from django.urls import reverse

from apps.core.design_edit import (
    contrast_ratio,
    match_zero_token_preset,
    sanitize_biolink_patch,
)
from apps.core.design_views import VenueAiDesignEditView, VenueAiDesignUndoView
from apps.core.permissions import IsVenueOwner


def test_zero_token_preset_matching_avoids_ai_for_common_styles():
    dark = match_zero_token_preset("Je veux un style noir luxe or", None, is_business=True)
    assert dark is not None
    assert dark["template"] == "modern"

    # Explicit copywriting requests bypass preset so AI generates custom text
    custom = match_zero_token_preset("Adapte la description pour un salon de coiffure", None, is_business=True)
    assert custom is None


def test_sanitize_biolink_patch_enforces_valid_fields_and_contrast():
    patch = sanitize_biolink_patch(
        {
            "template": "invalid_tpl",
            "background_color": "#FFFFFF",
            "primary_color": "#FFFFEE",  # unreadable light-on-light
            "tagline": "  Mon nouveau slogan  ",
        }
    )
    assert "template" not in patch
    assert patch["background_color"] == "#FFFFFF"
    assert contrast_ratio(patch["primary_color"], patch["background_color"]) >= 2.2
    assert patch["tagline"] == "Mon nouveau slogan"


def test_ai_design_edit_and_undo_urls_and_permissions():
    vid = uuid.uuid4()
    assert (
        reverse("venue-ai-design-edit", kwargs={"venue_id": vid})
        == f"/api/venues/{vid}/ai-design/edit/"
    )
    assert (
        reverse("venue-ai-design-undo", kwargs={"venue_id": vid})
        == f"/api/venues/{vid}/ai-design/undo/"
    )
    assert IsVenueOwner in VenueAiDesignEditView.permission_classes
    assert IsVenueOwner in VenueAiDesignUndoView.permission_classes
